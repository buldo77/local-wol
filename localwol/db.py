import os
import secrets
import sqlite3
import time
from contextlib import contextmanager

from werkzeug.security import generate_password_hash

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT NOT NULL UNIQUE COLLATE NOCASE,
  password_hash TEXT NOT NULL,
  is_admin INTEGER NOT NULL DEFAULT 0,
  is_active INTEGER NOT NULL DEFAULT 1,
  must_change INTEGER NOT NULL DEFAULT 1,
  session_version INTEGER NOT NULL DEFAULT 1,
  totp_secret TEXT,
  totp_pending TEXT,
  totp_last_step INTEGER NOT NULL DEFAULT 0,
  telegram_chat_id TEXT,
  telegram_code TEXT,
  created_at INTEGER NOT NULL,
  last_login INTEGER,
  lang TEXT NOT NULL DEFAULT '',
  browser_lang TEXT NOT NULL DEFAULT '',
  theme TEXT NOT NULL DEFAULT '',
  csv_separator TEXT NOT NULL DEFAULT '',
  notify TEXT NOT NULL DEFAULT '',
  telegram_ok_at INTEGER,
  telegram_error TEXT NOT NULL DEFAULT '',
  telegram_error_at INTEGER
);
CREATE TABLE IF NOT EXISTS recovery_codes (
  id INTEGER PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  code_hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS hosts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  name TEXT NOT NULL,
  mac TEXT NOT NULL,
  ip TEXT NOT NULL DEFAULT '',
  broadcast TEXT NOT NULL DEFAULT '',
  port INTEGER NOT NULL DEFAULT 9,
  check_method TEXT NOT NULL DEFAULT 'none',
  check_port INTEGER,
  notes TEXT NOT NULL DEFAULT '',
  wake_timeout INTEGER,
  UNIQUE (user_id, mac)
);
CREATE TABLE IF NOT EXISTS host_groups (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  name TEXT NOT NULL COLLATE NOCASE,
  UNIQUE (user_id, name)
);
CREATE TABLE IF NOT EXISTS group_members (
  group_id INTEGER NOT NULL REFERENCES host_groups(id) ON DELETE CASCADE,
  host_id INTEGER NOT NULL REFERENCES hosts(id) ON DELETE CASCADE,
  PRIMARY KEY (group_id, host_id)
);
CREATE TABLE IF NOT EXISTS schedules (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  kind TEXT NOT NULL,
  days TEXT NOT NULL DEFAULT '',
  run_date TEXT NOT NULL DEFAULT '',
  run_time TEXT NOT NULL,
  enabled INTEGER NOT NULL DEFAULT 1,
  last_run TEXT NOT NULL DEFAULT ''
);
-- What a schedule wakes: hosts, and groups with the hosts they have at that moment.
CREATE TABLE IF NOT EXISTS schedule_targets (
  schedule_id INTEGER NOT NULL REFERENCES schedules(id) ON DELETE CASCADE,
  host_id INTEGER REFERENCES hosts(id) ON DELETE CASCADE,
  group_id INTEGER REFERENCES host_groups(id) ON DELETE CASCADE,
  CHECK ((host_id IS NULL) <> (group_id IS NULL))
);
CREATE INDEX IF NOT EXISTS schedule_targets_schedule ON schedule_targets (schedule_id);
CREATE TABLE IF NOT EXISTS wake_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  host_id INTEGER REFERENCES hosts(id) ON DELETE SET NULL,
  host_name TEXT NOT NULL,
  mac TEXT NOT NULL,
  source TEXT NOT NULL,
  outcome TEXT NOT NULL,
  detail TEXT NOT NULL DEFAULT '',
  created_at INTEGER NOT NULL,
  finished_at INTEGER
);
CREATE INDEX IF NOT EXISTS wake_log_user ON wake_log (user_id, id DESC);
-- At most one wake in progress per host, whoever or whatever starts it.
CREATE UNIQUE INDEX IF NOT EXISTS wake_log_pending ON wake_log (host_id) WHERE outcome = 'pending';
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""
# Columns added after the first release.
TEXT = "TEXT NOT NULL DEFAULT ''"
USER_COLUMNS = {"lang": TEXT, "browser_lang": TEXT, "theme": TEXT, "csv_separator": TEXT, "notify": TEXT,
                "telegram_ok_at": "INTEGER", "telegram_error": TEXT, "telegram_error_at": "INTEGER"}
HOST_COLUMNS = {"wake_timeout": "INTEGER"}


def connect(path):
    conn = sqlite3.connect(path, timeout=15, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA synchronous = NORMAL")
    return conn


@contextmanager
def session(path):
    conn = connect(path)
    try:
        yield conn
    finally:
        conn.close()


@contextmanager
def transaction(conn):
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    conn.execute("COMMIT")


def get_setting(conn, key, default=""):
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(conn, key, value):
    conn.execute(
        "INSERT INTO settings VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )


def temporary_password():
    alphabet = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "-".join("".join(secrets.choice(alphabet) for _ in range(5)) for _ in range(3))


def create_user(conn, username, password, is_admin=False):
    return conn.execute(
        "INSERT INTO users (username, password_hash, is_admin, created_at) VALUES (?, ?, ?, ?)",
        (username, generate_password_hash(password), int(is_admin), int(time.time())),
    ).lastrowid


def secret_key(data_dir):
    path = os.path.join(data_dir, "secret.key")
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as handle:
            handle.write(secrets.token_hex(32))
    except FileExistsError:
        pass
    with open(path) as handle:
        key = handle.read().strip()
    if len(key) < 32:
        raise RuntimeError(f"{path} is damaged: delete it and restart (users will have to sign in again)")
    return key


def columns(conn, table):
    return {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}


def split_schedule_targets(conn, path):
    """Up to version 1.5 a schedule had a single host, in a column that SQLite can only remove by copying."""
    if "host_id" not in columns(conn, "schedules"):
        return
    copy = sqlite3.connect(path + ".before-1.6.0")
    try:
        conn.backup(copy)
    finally:
        copy.close()
    conn.execute("PRAGMA foreign_keys = OFF")
    kept = "id, user_id, kind, days, run_date, run_time, enabled, last_run"
    statements = {s.split("(")[0].split()[-1]: s for s in SCHEMA.split(";") if "CREATE TABLE" in s}
    with transaction(conn):
        conn.execute(statements["schedules"].replace("EXISTS schedules", "EXISTS schedules_new"))
        conn.execute(statements["schedule_targets"])
        conn.execute("INSERT INTO schedule_targets (schedule_id, host_id) SELECT id, host_id FROM schedules")
        conn.execute(f"INSERT INTO schedules_new ({kept}) SELECT {kept} FROM schedules")
        conn.execute("DROP TABLE schedules")
        conn.execute("ALTER TABLE schedules_new RENAME TO schedules")
    conn.execute("PRAGMA foreign_keys = ON")


def init(cfg):
    os.makedirs(cfg.data_dir, exist_ok=True)
    os.umask(0o077)
    # Data created by version 1.0.0, when the application was called WoL Panel.
    old = os.path.join(cfg.data_dir, "wolpanel.db")
    if os.path.exists(old) and not os.path.exists(cfg.db_path):
        for suffix in ("-wal", "-shm", ""):
            if os.path.exists(old + suffix):
                os.replace(old + suffix, cfg.db_path + suffix)
    with session(cfg.db_path) as conn:
        conn.execute("PRAGMA journal_mode = WAL")
        split_schedule_targets(conn, cfg.db_path)
        conn.executescript(SCHEMA)
        for table, added in (("users", USER_COLUMNS), ("hosts", HOST_COLUMNS)):
            existing = columns(conn, table)
            for column, kind in added.items():
                if column not in existing:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {kind}")
        conn.execute(
            "UPDATE wake_log SET outcome = 'ko', detail = 'Interrupted: the application restarted', "
            "finished_at = ? WHERE outcome = 'pending'",
            (int(time.time()),),
        )
        if not conn.execute("SELECT 1 FROM users LIMIT 1").fetchone():
            password = cfg.admin_password or temporary_password()
            create_user(conn, cfg.admin_username, password, is_admin=True)
            print(f"Administrator account '{cfg.admin_username}' created.", flush=True)
            if not cfg.admin_password:
                print(f"Temporary password: {password}  (you will be asked to change it)", flush=True)
        else:
            admins = [r[0] for r in conn.execute(
                "SELECT username FROM users WHERE is_admin = 1 AND is_active = 1 ORDER BY username")]
            print(f"Accounts already exist in {cfg.data_dir}, so no temporary password is shown. "
                  f"Administrators: {', '.join(admins) or 'none active'}. To set a new password: "
                  "docker exec local-wol python -m localwol.cli reset-user NAME", flush=True)
