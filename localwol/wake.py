"""Wake jobs and the scheduler that starts them on time."""
import logging
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from . import db, i18n, net, telegram
from .i18n import Msg, Stamp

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

    def notify(self, user_id, message):
        """Send a Telegram message to the user, if connected, in their language. Never raises."""
        try:
            with db.session(self.cfg.db_path) as conn:
                row = conn.execute("SELECT telegram_chat_id, lang, browser_lang FROM users WHERE id = ?",
                                   (user_id,)).fetchone()
                token = db.get_setting(conn, "telegram_token")
            if row:
                telegram.notify(token, row["telegram_chat_id"],
                                i18n.tr(i18n.pick(row["lang"], row["browser_lang"]), message))
        except Exception:
            # A notification must never change the result of a wake.
            log.exception("Notification failed")

    def _run(self, log_id, host, source):
        def tell(template, **values):
            origin = Msg(" (scheduled)") if source == "schedule" else ""
            self.notify(host["user_id"], Msg(template, name=host["name"], origin=origin, **values))

        try:
            outcome, detail = self._wake(host, lambda: tell("⏳ {name}: wake packet sent{origin}"))
        except OSError as exc:
            outcome, detail = "ko", Msg("Packet not sent. {error}", error=str(exc))
        except Exception:
            log.exception("Wake failed")
            outcome, detail = "ko", Msg("Unexpected error, see the container log")
        with db.session(self.cfg.db_path) as conn:
            conn.execute(
                "UPDATE wake_log SET outcome = ?, detail = ?, finished_at = ? WHERE id = ?",
                (outcome, str(detail), int(time.time()), log_id),
            )
        label = {"ok": "✅ OK", "ko": "❌ KO", "sent": Msg("📨 Sent")}[outcome]
        tell("{label} {name}{origin}: {detail}", label=label, detail=detail)

    def _wake(self, host, on_sent):
        check = (host["check_method"], host["ip"], host["check_port"])
        first = net.check(*check)
        before = first["online"]
        started = time.monotonic()
        sent = net.send_magic(host["mac"], host["broadcast"], host["port"],
                              net.attached_networks(self.cfg.interfaces))
        if before is None:
            return "sent", Msg("Packet sent to {targets}. Result not verified: no online check set",
                               targets=", ".join(sent))
        if before:
            return "ok", Msg("Already on")
        on_sent()
        while time.monotonic() - started < self.cfg.wake_timeout:
            time.sleep(self.poll)
            if net.is_online(*check):
                return "ok", Msg("On after {seconds} seconds", seconds=round(time.monotonic() - started))
        problem = net.check(*check)["error"] or first["error"]
        if problem:
            return "ko", Msg("No answer within {seconds} seconds. {problem}", seconds=self.cfg.wake_timeout,
                             problem=problem)
        return "ko", Msg("No answer within {seconds} seconds", seconds=self.cfg.wake_timeout)


class Scheduler:
    """Starts scheduled wakes. Runs every 10 seconds and remembers when it last ran, so that
    occurrences missed while the application was stopped are recorded and notified."""

    LOOKBACK = timedelta(days=31)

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
        tz, now_utc, today = self.cfg.tz, now.astimezone(timezone.utc), now.date()
        with db.session(self.cfg.db_path) as conn:
            seen = db.get_setting(conn, "scheduler_seen")
            # Occurrences after `since` and more than GRACE ago were missed: the scheduler was not running.
            since = datetime.fromtimestamp(float(seen), timezone.utc) if seen else now_utc
            since = min(max(since, now_utc - self.LOOKBACK), now_utc)
            for item in conn.execute(
                "SELECT s.* FROM schedules s JOIN users u ON u.id = s.user_id "
                "WHERE s.enabled = 1 AND u.is_active = 1"
            ).fetchall():
                if item["kind"] == "once":
                    at = slot(item["run_date"], item["run_time"], tz)
                    if at > now_utc:
                        continue
                    on_time = now_utc - at < GRACE
                    due, missed = ([at], []) if on_time else ([], [at])
                    done = item["run_date"]
                else:
                    due, missed, done = [], [], item["last_run"]
                    day = since.astimezone(tz).date()
                    while day <= today:
                        at = slot(day.isoformat(), item["run_time"], tz)
                        if str(day.weekday()) in item["days"] and at <= now_utc and day.isoformat() > item["last_run"]:
                            if now_utc - at < GRACE:
                                due.append(at)
                            elif at > since:
                                missed.append(at)
                            done = day.isoformat()
                        day += timedelta(days=1)
                    if not due and not missed:
                        continue
                # Marked before starting, so a crash can never repeat the wake.
                conn.execute("UPDATE schedules SET last_run = ?, enabled = ? WHERE id = ?",
                             (done, 0 if item["kind"] == "once" else 1, item["id"]))
                host = conn.execute("SELECT * FROM hosts WHERE id = ?", (item["host_id"],)).fetchone()
                if missed:
                    self.record_missed(conn, host, missed)
                if due:
                    self.waker.start(conn, host, "schedule")
            db.set_setting(conn, "scheduler_seen", str(now_utc.timestamp()))
            if time.time() - self.last_cleanup > 86400:
                self.last_cleanup = time.time()
                conn.execute("DELETE FROM wake_log WHERE outcome <> 'pending' AND created_at < ?",
                             (int(time.time()) - self.cfg.log_days * 86400,))

    def record_missed(self, conn, host, instants):
        when = lambda at: Stamp(at.astimezone(self.cfg.tz).strftime("%a %d %b %H:%M"))
        if len(instants) == 1:
            detail = Msg("Missed the wake of {when}: the application was not running", when=when(instants[0]))
        else:
            detail = Msg("Missed {count} wakes, from {first} to {last}: the application was not running",
                         count=len(instants), first=when(instants[0]), last=when(instants[-1]))
        stamp = int(time.time())
        conn.execute(
            "INSERT INTO wake_log (user_id, host_id, host_name, mac, source, outcome, detail, created_at, "
            "finished_at) VALUES (?, ?, ?, ?, 'schedule', 'ko', ?, ?, ?)",
            (host["user_id"], host["id"], host["name"], host["mac"], str(detail), stamp, stamp))
        self.waker.pool.submit(self.waker.notify, host["user_id"], Msg(
            "{label} {name}{origin}: {detail}", label="❌ KO", name=host["name"], origin=Msg(" (scheduled)"),
            detail=detail))
