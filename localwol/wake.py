"""Wake jobs and the scheduler that starts them on time."""
import logging
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from . import db, net, telegram

log = logging.getLogger("localwol.wake")
GRACE = timedelta(minutes=5)


def slot(date_text, time_text, tz):
    """The instant in UTC, so that a time skipped by daylight saving still exists (one hour later)."""
    return datetime.fromisoformat(f"{date_text}T{time_text}").replace(tzinfo=tz).astimezone(timezone.utc)


class Waker:
    def __init__(self, cfg):
        self.cfg = cfg
        self.poll = 3
        self.pool = ThreadPoolExecutor(16, thread_name_prefix="wake")

    def start(self, conn, host, source):
        """Record the wake and run it in background. False if one is already in progress."""
        try:
            log_id = conn.execute(
                "INSERT INTO wake_log (user_id, host_id, host_name, mac, source, outcome, created_at) "
                "VALUES (?, ?, ?, ?, ?, 'pending', ?)",
                (host["user_id"], host["id"], host["name"], host["mac"], source, int(time.time())),
            ).lastrowid
        except sqlite3.IntegrityError:
            return False
        self.pool.submit(self._run, log_id, dict(host), source)
        return True

    def _run(self, log_id, host, source):
        def tell(text):
            try:
                with db.session(self.cfg.db_path) as conn:
                    row = conn.execute("SELECT telegram_chat_id FROM users WHERE id = ?",
                                       (host["user_id"],)).fetchone()
                    token = db.get_setting(conn, "telegram_token")
                telegram.notify(token, row and row["telegram_chat_id"], text)
            except Exception:
                # A notification must never change the result of a wake.
                log.exception("Notification failed")

        origin = " (scheduled)" if source == "schedule" else ""
        try:
            outcome, detail = self._wake(host, lambda: tell(f"⏳ {host['name']}: wake packet sent{origin}"))
        except OSError as exc:
            outcome, detail = "ko", f"Packet not sent. {exc}"
        except Exception:
            log.exception("Wake failed")
            outcome, detail = "ko", "Unexpected error, see the container log"
        with db.session(self.cfg.db_path) as conn:
            conn.execute(
                "UPDATE wake_log SET outcome = ?, detail = ?, finished_at = ? WHERE id = ?",
                (outcome, detail, int(time.time()), log_id),
            )
        label = {"ok": "✅ OK", "ko": "❌ KO", "sent": "📨 Sent"}[outcome]
        tell(f"{label} {host['name']}{origin}: {detail}")

    def _wake(self, host, on_sent):
        check = (host["check_method"], host["ip"], host["check_port"])
        before = net.is_online(*check)
        started = time.monotonic()
        sent = net.send_magic(host["mac"], host["broadcast"], host["port"],
                              net.attached_networks(self.cfg.interfaces))
        if before is None:
            return "sent", f"Packet sent to {', '.join(sent)}. Result not verified: no online check set"
        if before:
            return "ok", "Already on"
        on_sent()
        while time.monotonic() - started < self.cfg.wake_timeout:
            time.sleep(self.poll)
            if net.is_online(*check):
                return "ok", f"On after {round(time.monotonic() - started)} seconds"
        return "ko", f"No answer within {self.cfg.wake_timeout} seconds"


class Scheduler:
    def __init__(self, cfg, waker):
        self.cfg, self.waker = cfg, waker
        self.last_cleanup = 0

    def run_forever(self):
        while True:
            try:
                self.tick(datetime.now(self.cfg.tz))
            except Exception:
                log.exception("Scheduler error")
            time.sleep(10)

    def start(self):
        threading.Thread(target=self.run_forever, name="scheduler", daemon=True).start()

    def tick(self, now):
        today = now.date().isoformat()
        with db.session(self.cfg.db_path) as conn:
            for item in conn.execute(
                "SELECT s.* FROM schedules s JOIN users u ON u.id = s.user_id "
                "WHERE s.enabled = 1 AND u.is_active = 1"
            ).fetchall():
                once = item["kind"] == "once"
                if not once and (str(now.weekday()) not in item["days"] or item["last_run"] == today):
                    continue
                late = now.astimezone(timezone.utc) - slot(item["run_date"] if once else today, item["run_time"], self.cfg.tz)
                if late < timedelta(0) or (not once and late >= GRACE):
                    continue
                # Marked before starting, so a crash can never repeat the wake.
                conn.execute("UPDATE schedules SET last_run = ?, enabled = ? WHERE id = ?",
                             (today, 0 if once else 1, item["id"]))
                host = conn.execute("SELECT * FROM hosts WHERE id = ?", (item["host_id"],)).fetchone()
                if late < GRACE:
                    self.waker.start(conn, host, "schedule")
                else:
                    stamp = int(time.time())
                    conn.execute(
                        "INSERT INTO wake_log (user_id, host_id, host_name, mac, source, outcome, detail, "
                        "created_at, finished_at) VALUES (?, ?, ?, ?, 'schedule', 'ko', ?, ?, ?)",
                        (host["user_id"], host["id"], host["name"], host["mac"],
                         "Missed: the application was not running at the scheduled time", stamp, stamp))
            if time.time() - self.last_cleanup > 86400:
                self.last_cleanup = time.time()
                conn.execute("DELETE FROM wake_log WHERE outcome <> 'pending' AND created_at < ?",
                             (int(time.time()) - self.cfg.log_days * 86400,))
