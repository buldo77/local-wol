"""Backup of the data folder: when, where, and the way back.

A backup holds the database, the key of the sessions and the certificates. It is written to a folder of the
NAS, to a network share (SMB) and to an S3 compatible storage, whichever are turned on.
"""
import hashlib
import io
import json
import logging
import os
import re
import secrets
import shutil
import sqlite3
import tempfile
import threading
import time
import zipfile
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from . import __version__, db, s3
from .i18n import Explained, Msg
from .wake import slot

log = logging.getLogger("localwol.backup")
NAME = re.compile(r"local-wol-\d{8}-\d{6}\.zip(\.enc)?")
MAGIC = b"LOCALWOL-BACKUP-1\n"
MEMBERS = re.compile(r"localwol\.db|secret\.key|tls/(custom|generated)\.(crt|key|json)")
MIN_PASSWORD = 12
SECRETS = ("password", "smb_password", "s3_secret_key")
DEFAULTS = {
    "enabled": True, "day": "", "time": "03:00", "keep": 7, "password": "",
    "local": True, "folder": "",
    "smb": False, "smb_server": "", "smb_share": "", "smb_folder": "", "smb_username": "", "smb_password": "",
    "s3": False, "s3_endpoint": "", "s3_region": "us-east-1", "s3_bucket": "", "s3_folder": "",
    "s3_access_key": "", "s3_secret_key": "",
}


class BackupError(Explained):
    pass


# ---- settings -------------------------------------------------------------

def settings(conn, cfg):
    saved = json.loads(db.get_setting(conn, "backup", "{}"))
    return {**DEFAULTS, "folder": default_folder(cfg), **saved}


def default_folder(cfg):
    return os.path.join(cfg.data_dir, "backups")


def _folder(text):
    parts = [p for p in re.split(r"[\\/]+", text) if p]
    if any(p in (".", "..") for p in parts) or re.search(r'[\x00-\x1f<>:"|?*]', text):
        raise BackupError("The folder name contains characters that are not allowed")
    return "/".join(parts)


def validate(form, current, cfg):
    """Settings from the form. An empty password keeps the saved one."""
    get = lambda key: str(form.get(key) or "").strip()
    new = {key: bool(form.get(key)) if isinstance(default, bool) else get(key) for key, default in DEFAULTS.items()}
    for key in SECRETS:
        new[key] = str(form.get(key) or "") or current[key]
    if form.get("no_password"):
        new["password"] = ""
    elif form.get("password") and len(new["password"]) < MIN_PASSWORD:
        raise BackupError("The encryption password must have at least {count} characters", count=MIN_PASSWORD)
    if new["day"] not in ("", *"0123456"):
        raise BackupError("Choose when to repeat")
    try:
        new["time"] = datetime.strptime(new["time"], "%H:%M").strftime("%H:%M")
    except ValueError:
        raise BackupError("Enter a time, for example 07:30") from None
    if not re.fullmatch(r"[0-9]{1,3}", new["keep"]) or not 1 <= int(new["keep"]) <= 365:
        raise BackupError("The number of copies must be from 1 to 365")
    new["keep"] = int(new["keep"])
    if new["enabled"] and not (new["local"] or new["smb"] or new["s3"]):
        raise BackupError("Choose at least one place for the backup")
    folder = os.path.normpath(new["folder"] or default_folder(cfg))
    if not any(folder == root or folder.startswith(root + "/") for root in (default_folder(cfg), cfg.backup_mount)):
        raise BackupError("The folder must be {default}, or {mount} and its subfolders", default=default_folder(cfg),
                          mount=cfg.backup_mount)
    new["folder"] = folder
    new["smb_folder"], new["s3_folder"] = _folder(new["smb_folder"]), _folder(new["s3_folder"])
    if new["smb"]:
        if not re.fullmatch(r"[A-Za-z0-9._-]{1,253}", new["smb_server"]):
            raise BackupError("Enter the name or the IP address of the server, without slashes")
        if not re.fullmatch(r'[^\\/:*?"<>|\x00-\x1f]{1,80}', new["smb_share"]):
            raise BackupError("Enter the name of the shared folder, without slashes")
        if not new["smb_username"] or not new["smb_password"]:
            raise BackupError("Enter the username and the password of the network share")
    if new["s3"]:
        address = urlsplit(new["s3_endpoint"].rstrip("/"))
        if address.scheme not in ("http", "https") or not re.fullmatch(r"[A-Za-z0-9.-]+(:\d{1,5})?", address.netloc) \
                or address.path or address.query or address.fragment:
            raise BackupError("The S3 address must be like https://s3.example.com, without the bucket")
        new["s3_endpoint"] = f"{address.scheme}://{address.netloc.lower()}"
        new["s3_region"] = new["s3_region"] or "us-east-1"
        if not re.fullmatch(r"[A-Za-z0-9-]{1,40}", new["s3_region"]):
            raise BackupError("The S3 region is not valid")
        if not re.fullmatch(r"[A-Za-z0-9._-]{3,63}", new["s3_bucket"]):
            raise BackupError("The name of the bucket is not valid")
        if not re.fullmatch(r"[!-~]+", new["s3_access_key"]) or not new["s3_secret_key"]:
            raise BackupError("Enter the access key and the secret key of the S3 storage")
    return new


def save(conn, values):
    with db.transaction(conn):
        db.set_setting(conn, "backup", json.dumps(values))
        # The next backup is the next time chosen, not one that has already passed.
        db.set_setting(conn, "backup_slot", str(time.time()))


def last(conn):
    """Result of the last backup, or None."""
    return json.loads(db.get_setting(conn, "backup_last", "null"))


# ---- content --------------------------------------------------------------

def create(cfg):
    """The backup as bytes. The copy of the database is consistent even while the application writes."""
    out = io.BytesIO()
    with tempfile.TemporaryDirectory(dir=cfg.data_dir, prefix=".backup-") as folder:
        path = os.path.join(folder, "localwol.db")
        with db.session(cfg.db_path) as source:
            target = sqlite3.connect(path)
            try:
                source.backup(target)
                target.execute("PRAGMA journal_mode = DELETE")
            finally:
                target.close()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.write(path, "localwol.db")
            for name in ("secret.key", *(f"tls/{n}" for n in _list(os.path.join(cfg.data_dir, "tls")))):
                if MEMBERS.fullmatch(name) and os.path.exists(os.path.join(cfg.data_dir, name)):
                    archive.write(os.path.join(cfg.data_dir, name), name)
            archive.writestr("version.txt", f"Local-WoL {__version__}\n")
    return out.getvalue()


def _list(folder):
    return sorted(os.listdir(folder)) if os.path.isdir(folder) else []


def _key(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2 ** 15, r=8, p=1, maxmem=2 ** 26, dklen=32)


def encrypt(data, password):
    salt, nonce = secrets.token_bytes(16), secrets.token_bytes(12)
    return MAGIC + salt + nonce + AESGCM(_key(password, salt)).encrypt(nonce, data, MAGIC)


def decrypt(data, password):
    start = len(MAGIC)
    salt, nonce = data[start:start + 16], data[start + 16:start + 28]
    try:
        return AESGCM(_key(password, salt)).decrypt(nonce, data[start + 28:], MAGIC)
    except InvalidTag:
        raise BackupError("Wrong password, or damaged file") from None


def _expired(names, keep):
    """Only files made by a backup are ever deleted."""
    return sorted(n for n in names if NAME.fullmatch(n))[:-keep]


# ---- destinations ---------------------------------------------------------

def _to_folder(conf, name, data):
    folder = conf["folder"]
    try:
        os.makedirs(folder, exist_ok=True)
        part = os.path.join(folder, f".{name}.part")
        with open(part, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(part, os.path.join(folder, name))
        for old in _expired(os.listdir(folder), conf["keep"]):
            os.remove(os.path.join(folder, old))
    except OSError as exc:
        raise BackupError("The folder {folder} cannot be used: {error}. Check that it is mounted in the container "
                          "and that Local-WoL can write to it", folder=folder,
                          error=exc.strerror or str(exc)) from None


def _to_share(conf, name, data):
    import smbclient  # slow to load, and only needed here
    logging.getLogger("smbprotocol").setLevel(logging.WARNING)
    root = rf"\\{conf['smb_server']}\{conf['smb_share']}"
    folder = "\\".join([root, *filter(None, conf["smb_folder"].split("/"))])
    cache = {}
    options = {"username": conf["smb_username"], "password": conf["smb_password"], "connection_timeout": 20,
               "connection_cache": cache}
    try:
        if conf["smb_folder"]:
            smbclient.makedirs(folder, exist_ok=True, **options)
        with smbclient.open_file(rf"{folder}\{name}.part", mode="wb", **options) as handle:
            handle.write(data)
        smbclient.replace(rf"{folder}\{name}.part", rf"{folder}\{name}", **options)
        for old in _expired(smbclient.listdir(folder, **options), conf["keep"]):
            smbclient.remove(rf"{folder}\{old}", **options)
    except Exception as exc:  # the library has many unrelated error classes
        if "LOGON_FAILURE" in str(exc):
            raise BackupError("The network share refused the username or the password") from None
        raise BackupError("The network share cannot be used: {error}",
                          error=(getattr(exc, "strerror", None) or str(exc) or type(exc).__name__)[:300]) from None
    finally:
        try:
            smbclient.reset_connection_cache(fail_on_error=False, connection_cache=cache)
        except Exception:
            log.debug("Closing the network share failed", exc_info=True)


def _to_s3(conf, name, data):
    access = {k: conf[f"s3_{k}"] for k in ("endpoint", "region", "bucket", "access_key", "secret_key")}
    prefix = f"{conf['s3_folder']}/" if conf["s3_folder"] else ""
    try:
        s3.put(access, prefix + name, data)
        for old in _expired(s3.names(access, prefix), conf["keep"]):
            s3.delete(access, prefix + old)
    except s3.S3Error as exc:
        raise BackupError("The S3 storage cannot be used: {error}", error=str(exc)[:300]) from None


DESTINATIONS = {"local": _to_folder, "smb": _to_share, "s3": _to_s3}


# ---- execution ------------------------------------------------------------

def latest_slot(conf, now, tz):
    """The last moment at which a backup was due."""
    day = now.astimezone(tz).date()
    while True:
        if conf["day"] in ("", str(day.weekday())):
            at = slot(day.isoformat(), conf["time"], tz)
            if at <= now:
                return at
        day -= timedelta(days=1)


class Runner:
    def __init__(self, cfg, waker):
        self.cfg, self.waker = cfg, waker
        self.lock = threading.Lock()

    @property
    def running(self):
        return self.lock.locked()

    def start(self):
        threading.Thread(target=self._forever, name="backup", daemon=True).start()

    def _forever(self):
        while True:
            try:
                self.tick(datetime.now(timezone.utc))
            except Exception:
                log.exception("Backup error")
            time.sleep(20)

    def tick(self, now):
        """Run the backup if one is due, also when its time passed while the application was stopped."""
        with db.session(self.cfg.db_path) as conn:
            conf, done = settings(conn, self.cfg), db.get_setting(conn, "backup_slot")
            if not done:
                db.set_setting(conn, "backup_slot", str(now.timestamp()))
                return
            if not conf["enabled"] or latest_slot(conf, now, self.cfg.tz).timestamp() <= float(done):
                return
            db.set_setting(conn, "backup_slot", str(now.timestamp()))
        self.run()

    def run_in_background(self):
        """False if a backup is already in progress."""
        if not self.lock.acquire(blocking=False):
            return False
        threading.Thread(target=self._work, name="backup-now", daemon=True).start()
        return True

    def run(self):
        if self.lock.acquire(blocking=False):
            self._work()

    def _work(self):
        try:
            with db.session(self.cfg.db_path) as conn:
                conf = settings(conn, self.cfg)
            name = datetime.now(self.cfg.tz).strftime("local-wol-%Y%m%d-%H%M%S.zip")
            results, size = [], 0
            try:
                data = create(self.cfg)
                if conf["password"]:
                    name, data = name + ".enc", encrypt(data, conf["password"])
                size = len(data)
            except Exception:
                log.exception("Backup not created")
                results = [["", str(Msg("Unexpected error, see the container log"))]]
            else:
                for place, send in DESTINATIONS.items():
                    if conf[place]:
                        error = ""
                        try:
                            send(conf, name, data)
                        except BackupError as exc:
                            error = str(exc.text)
                        except Exception:
                            log.exception("Backup failed")
                            error = str(Msg("Unexpected error, see the container log"))
                        results.append([place, error])
            for place, error in results:
                if error:
                    log.warning("Backup, %s: %s", place or "all", error)
            with db.session(self.cfg.db_path) as conn:
                db.set_setting(conn, "backup_last", json.dumps(
                    {"at": int(time.time()), "name": name, "size": size, "results": results}))
                admins = [r["id"] for r in conn.execute("SELECT id FROM users WHERE is_admin = 1 AND is_active = 1")]
            if any(error for _, error in results):
                for user_id in admins:
                    self.waker.notify(user_id, Msg("❌ The backup of Local-WoL failed. See the Backup page."))
        except Exception:
            log.exception("Backup failed")
        finally:
            self.lock.release()


# ---- restore --------------------------------------------------------------

def prepare_restore(cfg, path, password=""):
    """Check a backup and leave it ready: it takes the place of the data at the next start."""
    with open(path, "rb") as handle:
        data = handle.read()
    if data.startswith(MAGIC):
        if not password:
            raise BackupError("This backup is encrypted: its password is needed")
        data = decrypt(data, password)
    ready, work = os.path.join(cfg.data_dir, "restore"), os.path.join(cfg.data_dir, "restore.part")
    shutil.rmtree(work, ignore_errors=True)
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = [n for n in archive.namelist() if MEMBERS.fullmatch(n)]
            if "localwol.db" not in names:
                raise BackupError("This file is not a backup of Local-WoL")
            for name in names:
                target = os.path.join(work, name)
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with open(target, "wb") as handle:
                    handle.write(archive.read(name))
        with db.session(os.path.join(work, "localwol.db")) as conn:
            if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise BackupError("The database in this backup is damaged")
            users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            hosts = conn.execute("SELECT COUNT(*) FROM hosts").fetchone()[0]
    except (zipfile.BadZipFile, sqlite3.DatabaseError):
        shutil.rmtree(work, ignore_errors=True)
        raise BackupError("This file is not a backup of Local-WoL") from None
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise
    shutil.rmtree(ready, ignore_errors=True)
    os.replace(work, ready)
    return users, hosts


def apply_restore(cfg):
    """At the start: put the restored files in place and keep the previous ones aside."""
    ready = os.path.join(cfg.data_dir, "restore")
    if not os.path.exists(os.path.join(ready, "localwol.db")):
        return
    aside = os.path.join(cfg.data_dir, datetime.now(cfg.tz).strftime("before-restore-%Y%m%d-%H%M%S"))
    os.makedirs(aside, exist_ok=True)
    # The database goes last: until then an interrupted restore starts again from here.
    for name in ("tls", "secret.key", "localwol.db"):
        for suffix in ("-wal", "-shm", "") if name == "localwol.db" else ("",):
            current = os.path.join(cfg.data_dir, name + suffix)
            if os.path.exists(current) and (name == "localwol.db" or os.path.exists(os.path.join(ready, name))):
                os.replace(current, os.path.join(aside, name + suffix))
        if os.path.exists(os.path.join(ready, name)):
            os.replace(os.path.join(ready, name), os.path.join(cfg.data_dir, name))
    shutil.rmtree(ready, ignore_errors=True)
    with db.session(cfg.db_path) as conn:
        now = str(time.time())
        # Wakes and backups due between the backup and now were not missed.
        for key in ("scheduler_seen", "backup_slot"):
            db.set_setting(conn, key, now)
    print(f"Backup restored. The previous data is in {aside}", flush=True)
