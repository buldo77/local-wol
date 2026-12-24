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


def wanted(choice, kind, source):
    """Whether the user asked for this message. Messages without a kind, such as a failed backup, always pass."""
    if choice == "errors":
        return kind in ("", "ko")
    if choice == "schedules":
        return not kind or source == "schedule"
    return True


def _origin(source):
    return Msg(" (scheduled)") if source == "schedule" else ""


def _names(hosts):
    return ", ".join(h["name"] for h in hosts[:10]) + (", …" if len(hosts) > 10 else "")


class Waker:
    def __init__(self, cfg):
        self.cfg = cfg
        self.poll = 3
        # A thread waits for each host until it answers: with too few, the packets of the other hosts would
        # leave late. With a ping each, this stays within the pids_limit of the compose files.
        self.pool = ThreadPoolExecutor(48, thread_name_prefix="wake")

    def _record(self, conn, host, source):
        """The id of a new wake in the history, or None if one is already in progress."""
        try:
            return conn.execute(
                "INSERT INTO wake_log (user_id, host_id, host_name, mac, source, outcome, created_at) "
                "VALUES (?, ?, ?, ?, ?, 'pending', ?)",
                (host["user_id"], host["id"], host["name"], host["mac"], source, int(time.time())),
            ).lastrowid
        except sqlite3.IntegrityError:
            return None

    def start(self, conn, host, source):
        """Record the wake and run it in background. False if one is already in progress."""
        log_id = self._record(conn, host, source)
        if log_id is None:
            return False
        self.pool.submit(self._run, log_id, dict(host), source)
        return True

    def start_many(self, conn, hosts, source):
        """Wake several hosts with a single message for the start. Returns how many were started."""
        if len(hosts) == 1:
            return 1 if self.start(conn, hosts[0], source) else 0
        started = [(log_id, dict(h)) for h in hosts if (log_id := self._record(conn, h, source)) is not None]
        if started:
            self.pool.submit(self.notify, started[0][1]["user_id"], Msg(
                "⏳ Waking {count} hosts{origin}: {names}", count=len(started), origin=_origin(source),
                names=_names([h for _, h in started])), "start", source)
        for log_id, host in started:
            self.pool.submit(self._run, log_id, host, source, True)
        return len(started)

    def notify(self, user_id, message, kind="", source=""):
        """Send a Telegram message to the user, if connected and wanted, in their language. Never raises."""
        try:
            with db.session(self.cfg.db_path) as conn:
                row = conn.execute("SELECT telegram_chat_id, lang, browser_lang, notify FROM users WHERE id = ?",
                                   (user_id,)).fetchone()
                token = db.get_setting(conn, "telegram_token")
            if not row or not wanted(row["notify"], kind, source):
                return
            error = None
            try:
                done = telegram.notify(token, row["telegram_chat_id"],
                                       i18n.tr(i18n.pick(row["lang"], row["browser_lang"]), message))
            except telegram.TelegramError as exc:
                error = exc
            if error or done:
                with db.session(self.cfg.db_path) as conn:
                    telegram.record(conn, user_id, error)
        except Exception:
            # A notification must never change the result of a wake.
            log.exception("Notification failed")

    def _run(self, log_id, host, source, announced=False):
        def tell(template, kind, **values):
            self.notify(host["user_id"], Msg(template, name=host["name"], origin=_origin(source), **values), kind,
                        source)

        try:
            outcome, detail = self._wake(
                host, lambda: announced or tell("⏳ {name}: wake packet sent{origin}", "start"))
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
        tell("{label} {name}{origin}: {detail}", outcome, label=label, detail=detail)

    def _wake(self, host, on_sent):
        check = (host["check_method"], host["ip"], host["check_port"])
        before = net.check(*check)["online"]
        started = time.monotonic()
        sent = net.send_magic(host["mac"], host["broadcast"], host["port"],
                              net.attached_networks(self.cfg.interfaces))
        if before is None:
            return "sent", Msg("Packet sent to {targets}. Result not verified: no online check set",
                               targets=", ".join(sent))
        if before:
            return "ok", Msg("Already on")
        on_sent()
        limit = host["wake_timeout"] or self.cfg.wake_timeout
        while time.monotonic() - started < limit:
            time.sleep(self.poll)
            if net.is_online(*check):
                return "ok", Msg("On after {seconds} seconds", seconds=round(time.monotonic() - started))
        last = net.check(*check)
        if last["online"]:
            return "ok", Msg("On after {seconds} seconds", seconds=round(time.monotonic() - started))
        problem = last["error"]
        if problem:
            return "ko", Msg("No answer within {seconds} seconds. {problem}", seconds=limit, problem=problem)
        return "ko", Msg("No answer within {seconds} seconds", seconds=limit)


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
                hosts = conn.execute(
                    "SELECT * FROM hosts WHERE id IN (SELECT host_id FROM schedule_targets WHERE schedule_id = :id "
                    "UNION SELECT m.host_id FROM schedule_targets t JOIN group_members m ON m.group_id = t.group_id "
                    "WHERE t.schedule_id = :id) ORDER BY name COLLATE NOCASE", {"id": item["id"]}).fetchall()
                if missed and hosts:
                    self.record_missed(conn, hosts, missed)
                if due and hosts:
                    self.waker.start_many(conn, hosts, "schedule")
            db.set_setting(conn, "scheduler_seen", str(now_utc.timestamp()))
            if time.time() - self.last_cleanup > 86400:
                self.last_cleanup = time.time()
                conn.execute("DELETE FROM wake_log WHERE outcome <> 'pending' AND created_at < ?",
                             (int(time.time()) - self.cfg.log_days * 86400,))

    def record_missed(self, conn, hosts, instants):
        when = lambda at: Stamp(at.astimezone(self.cfg.tz).strftime("%a %d %b %H:%M"))
        if len(instants) == 1:
            detail = Msg("Missed the wake of {when}: the application was not running", when=when(instants[0]))
        else:
            detail = Msg("Missed {count} wakes, from {first} to {last}: the application was not running",
                         count=len(instants), first=when(instants[0]), last=when(instants[-1]))
        stamp = int(time.time())
        conn.executemany(
            "INSERT INTO wake_log (user_id, host_id, host_name, mac, source, outcome, detail, created_at, "
            "finished_at) VALUES (?, ?, ?, ?, 'schedule', 'ko', ?, ?, ?)",
            [(h["user_id"], h["id"], h["name"], h["mac"], str(detail), stamp, stamp) for h in hosts])
        self.waker.pool.submit(self.waker.notify, hosts[0]["user_id"], Msg(
            "{label} {name}{origin}: {detail}", label="❌ KO", name=_names(hosts), origin=_origin("schedule"),
            detail=detail), "ko", "schedule")
