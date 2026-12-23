"""Emergency access: python -m localwol.cli reset-user NAME"""
import sys

from werkzeug.security import generate_password_hash

from . import db
from .config import Config


def main(argv):
    if len(argv) != 2 or argv[0] != "reset-user":
        print("Usage: python -m localwol.cli reset-user USERNAME")
        return 2
    password = db.temporary_password()
    with db.session(Config().db_path) as conn:
        user = conn.execute("SELECT id FROM users WHERE username = ?", (argv[1],)).fetchone()
        if not user:
            print("No such user")
            return 1
        with db.transaction(conn):
            conn.execute(
                "UPDATE users SET password_hash = ?, must_change = 1, is_active = 1, totp_secret = NULL, "
                "totp_pending = NULL, session_version = session_version + 1 WHERE id = ?",
                (generate_password_hash(password), user["id"]))
            conn.execute("DELETE FROM recovery_codes WHERE user_id = ?", (user["id"],))
    print(f"Temporary password for {argv[1]}: {password}\nTwo-factor authentication has been removed.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
