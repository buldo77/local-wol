"""Emergency access.

    python -m localwol.cli list-users
    python -m localwol.cli reset-user NAME
    python -m localwol.cli restore FILE
"""
import getpass
import os
import sys

from werkzeug.security import generate_password_hash

from . import backup, db
from .config import Config

USAGE = "Usage: python -m localwol.cli list-users | reset-user USERNAME | restore FILE"


def run_as_data_owner(path):
    """`docker exec` runs as root: files created as root would lock the application out of its data."""
    if os.getuid() == 0 and os.path.exists(path):
        owner = os.stat(path)
        os.setgroups([])
        os.setgid(owner.st_gid)
        os.setuid(owner.st_uid)


def describe(conn):
    rows = conn.execute("SELECT username, is_admin, is_active FROM users ORDER BY is_admin DESC, username").fetchall()
    return "\n".join(f"  {r['username']}{' (administrator)' if r['is_admin'] else ''}"
                     f"{'' if r['is_active'] else ' (disabled)'}" for r in rows)


def restore(cfg, name):
    """FILE is a path in the container, or the name of a file in the folder of the backups."""
    path = name if os.path.exists(name) else os.path.join(backup.default_folder(cfg), name)
    run_as_data_owner(cfg.data_dir)
    os.umask(0o077)
    try:
        password = os.environ.get("BACKUP_PASSWORD", "")
        with open(path, "rb") as handle:
            encrypted = handle.read(len(backup.MAGIC)) == backup.MAGIC
        if encrypted and not password and sys.stdin.isatty():
            password = getpass.getpass("Password of the backup: ")
        users, hosts = backup.prepare_restore(cfg, path, password)
    except backup.BackupError as exc:
        print(f"{exc}.")
        return 1
    except OSError as exc:
        print(f"{path} cannot be read: {exc.strerror}.")
        return 1
    print(f"Backup ready: {users} users, {hosts} hosts. Restart the container to put it in place; the current data "
          "will be kept in a before-restore folder.")
    return 0


def main(argv):
    cfg = Config()
    if len(argv) == 2 and argv[0] == "restore":
        return restore(cfg, argv[1])
    path = cfg.db_path
    if not os.path.exists(path):
        print(f"No data in {os.path.dirname(path)}: start the application first.")
        return 1
    run_as_data_owner(path)
    with db.session(path) as conn:
        if argv == ["list-users"]:
            print("Accounts:\n" + describe(conn))
            return 0
        if len(argv) != 2 or argv[0] != "reset-user":
            print(USAGE)
            return 2
        user = conn.execute("SELECT id, username FROM users WHERE username = ?", (argv[1],)).fetchone()
        if not user:
            print(f"There is no account called {argv[1]}. Accounts:\n" + describe(conn))
            return 1
        password = db.temporary_password()
        with db.transaction(conn):
            conn.execute(
                "UPDATE users SET password_hash = ?, must_change = 1, is_active = 1, totp_secret = NULL, "
                "totp_pending = NULL, session_version = session_version + 1 WHERE id = ?",
                (generate_password_hash(password), user["id"]))
            conn.execute("DELETE FROM recovery_codes WHERE user_id = ?", (user["id"],))
    print(f"Temporary password for {user['username']}: {password}\n"
          "Two-factor authentication has been removed: it is set up again at the next sign-in.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
