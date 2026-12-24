import hmac
import re
import secrets
import sqlite3
import threading
import time
from datetime import date, datetime, timedelta

import pyotp
import segno
from flask import (Flask, Response, abort, flash, g, jsonify, redirect, render_template, request, session,
                   url_for)
from markupsafe import Markup, escape
from werkzeug.exceptions import NotFound
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import check_password_hash, generate_password_hash

from . import __version__, backup, db, forms, i18n, net, telegram
from .i18n import Msg
from .wake import Scheduler, Waker, slot

DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
PUBLIC = {"static", "healthz", "login", "login_code"}
MIN_PASSWORD = 10
CLOCK_SEARCH = 40  # steps of 30 s: clocks up to 20 minutes apart are recognised
PAGE = 50
THEMES = ("light", "dark")  # anything else follows the device
NOTIFY = ("errors", "schedules")  # anything else is every message
PREFERENCES = ("lang", "theme")


class Throttle:
    """Counts failures per key over a sliding window."""

    def __init__(self, window=900):
        self.window, self.items, self.lock = window, {}, threading.Lock()

    def blocked(self, limits):
        now = time.monotonic()
        with self.lock:
            self.items = {k: kept for k, v in self.items.items()
                          if (kept := [t for t in v if now - t < self.window])}
            return any(len(self.items.get(key, ())) >= limit for key, limit in limits.items())

    def fail(self, *keys):
        with self.lock:
            for key in keys:
                self.items.setdefault(key, []).append(time.monotonic())

    def clear(self, *keys):
        with self.lock:
            for key in keys:
                self.items.pop(key, None)


def create_app(cfg):
    cfg.tz  # an unknown TZ must stop the start, not break pages later
    backup.apply_restore(cfg)
    db.init(cfg)
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=db.secret_key(cfg.data_dir),
        SESSION_COOKIE_NAME="localwol",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=cfg.cookie_secure,
        PERMANENT_SESSION_LIFETIME=timedelta(hours=cfg.session_hours),
        MAX_CONTENT_LENGTH=1024 * 1024,
    )
    if cfg.trust_proxy:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)
    waker = app.waker = Waker(cfg)
    scheduler = app.scheduler = Scheduler(cfg, waker)
    backups = app.backups = backup.Runner(cfg, waker)
    if cfg.background:
        scheduler.start()
        backups.start()
    statuses = net.StatusCache()
    throttle = Throttle()
    dummy_hash = generate_password_hash(secrets.token_hex())

    # ---- language ---------------------------------------------------------

    def browser_lang():
        return request.accept_languages.best_match(list(i18n.LANGUAGES), "en")

    def lang():
        """The choice of the user; on the sign-in pages, the one made there or the last used on this device."""
        user = g.get("user")
        return i18n.pick(user["lang"] if user else "", session.get("lang"),
                         "" if user else request.cookies.get("lang"), browser_lang())

    def theme():
        user = g.get("user")
        chosen = user["theme"] if user else request.cookies.get("theme")
        return chosen if chosen in THEMES else ""

    def _(template, **values):
        return i18n.tr(lang(), Msg(template, **values))

    def rich(template, **values):
        """A text that contains HTML: only the values are escaped."""
        return Markup(i18n.lookup(lang(), template)).format(**{k: escape(v) for k, v in values.items()})

    def say(kind, template, **values):
        flash(_(template, **values), kind)

    def say_error(exc):
        flash(i18n.tr(lang(), exc.text) + ".", "error")

    def remember(response, user):
        """Keep the preferences on this device too, for the sign-in page."""
        for name in PREFERENCES:
            if user[name]:
                response.set_cookie(name, user[name], max_age=365 * 86400, secure=cfg.cookie_secure,
                                    httponly=True, samesite="Lax")
            else:
                response.delete_cookie(name, secure=cfg.cookie_secure, httponly=True, samesite="Lax")
        return response

    # ---- request plumbing -------------------------------------------------

    def conn():
        if "db" not in g:
            g.db = db.connect(cfg.db_path)
        return g.db

    @app.teardown_appcontext
    def close(_error):
        if "db" in g:
            g.pop("db").close()

    def one(sql, *args):
        return conn().execute(sql, args).fetchone()

    def rows(sql, *args):
        return conn().execute(sql, args).fetchall()

    def run(sql, *args):
        return conn().execute(sql, args)

    @app.before_request
    def guard():
        g.user = None
        if request.endpoint in ("static", "healthz"):
            return None
        if request.method == "POST":
            sent = request.form.get("csrf") or request.headers.get("X-CSRF-Token", "")
            if not hmac.compare_digest(sent.encode(), session.get("csrf", "").encode()) or not sent:
                if not session.get("uid"):
                    if wants_json():
                        return jsonify(error="signed out"), 401
                    say("error", "The page had expired. Try again.")
                    return redirect(url_for("login"))
                abort(400, "This page has expired. Reload it and try again.")
        if session.get("uid"):
            user = one("SELECT * FROM users WHERE id = ?", session["uid"])
            # Counted from the sign-in: an open page keeps asking for news and would never expire.
            fresh = time.time() - session.get("since", 0) < cfg.session_hours * 3600
            if fresh and user and user["is_active"] and user["session_version"] == session.get("sv"):
                g.user = user
                if user["browser_lang"] != browser_lang():
                    # For Telegram messages, which are written when no browser is there to ask.
                    run("UPDATE users SET browser_lang = ? WHERE id = ?", browser_lang(), user["id"])
            else:
                session.clear()
        if request.endpoint in PUBLIC:
            return None
        if not g.user:
            if request.path.startswith("/api/") or wants_json():
                return jsonify(error="signed out"), 401
            return redirect(url_for("login"))
        # First access: own password first, then the authenticator.
        if g.user["must_change"]:
            allowed, target = {"password", "logout"}, "password"
        elif cfg.require_2fa and not g.user["totp_secret"]:
            allowed, target = {"two_factor", "logout"}, "two_factor"
        else:
            allowed = None
        if allowed and request.endpoint not in allowed:
            return redirect(url_for(target))
        if request.path.startswith("/admin") and not g.user["is_admin"]:
            abort(403)
        return None

    def wants_json():
        return request.accept_mimetypes.best == "application/json"

    def csrf():
        if "csrf" not in session:
            session["csrf"] = secrets.token_urlsafe(24)
        return session["csrf"]

    @app.context_processor
    def context():
        ready = bool(g.get("user")) and not g.user["must_change"] and bool(
            g.user["totp_secret"] or not cfg.require_2fa)
        return {"csrf": csrf, "user": g.get("user"), "ready": ready, "cfg": cfg, "version": __version__,
                "_": _, "rich": rich, "lang": lang(), "theme": theme(), "languages": i18n.LANGUAGES,
                "DAYS": [i18n.date_text(lang(), d) for d in DAYS], "min_password": MIN_PASSWORD}

    @app.template_filter("when")
    def when(stamp):
        if not stamp:
            return _("Never")
        return i18n.date_text(lang(), datetime.fromtimestamp(stamp, cfg.tz).strftime("%d %b %Y, %H:%M"))

    @app.template_filter("day")
    def day(text):
        return i18n.date_text(lang(), date.fromisoformat(text).strftime("%a %d %b %Y"))

    @app.template_filter("size")
    def size(number):
        return f"{number / 1024:.0f} kB" if number < 1024 * 1024 else f"{number / 1024 / 1024:.1f} MB"

    @app.template_filter("result")
    def result(text):
        return i18n.tr(lang(), i18n.stored(text))

    @app.after_request
    def headers(response):
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
            "connect-src 'self'; manifest-src 'self'; form-action 'self'; base-uri 'none'; "
            "frame-ancestors 'none'")
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.errorhandler(400)
    @app.errorhandler(403)
    @app.errorhandler(404)
    @app.errorhandler(405)
    @app.errorhandler(413)
    @app.errorhandler(500)
    def error(exc):
        text = {403: "This page is for administrators only.",
                404: "This page or item does not exist, or it was deleted.",
                405: "This address only accepts the buttons of the application.",
                413: "The file is larger than 1 MB.",
                500: "Something went wrong. The details are in the container log."}.get(exc.code, exc.description)
        text = _(text)
        if wants_json():
            return jsonify(error=text), exc.code
        return render_template("error.html", text=text), exc.code

    @app.errorhandler(OverflowError)
    def too_large(_exc):
        # A number in the address that no record can have.
        return error(NotFound())

    @app.get("/healthz")
    def healthz():
        one("SELECT 1")
        return "ok"

    # ---- sign in ----------------------------------------------------------

    def sign_in(user):
        chosen = session.get("lang")
        session.clear()
        session.permanent = True
        session["uid"], session["sv"] = user["id"], user["session_version"]
        session["since"] = int(time.time())
        # A change of authenticator left halfway is dropped, the one in use stays.
        run("UPDATE users SET last_login = ?, totp_pending = CASE WHEN totp_secret IS NULL THEN totp_pending END "
            "WHERE id = ?", int(time.time()), user["id"])
        if chosen:
            run("UPDATE users SET lang = ? WHERE id = ?", chosen, user["id"])
        user = one("SELECT * FROM users WHERE id = ?", user["id"])
        return remember(redirect(url_for("index")), user)

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "GET":
            if g.user:
                return redirect(url_for("index"))
            if request.args.get("lang") in i18n.LANGUAGES:
                session["lang"] = request.args["lang"]
                return redirect(url_for("login"))
            return render_template("login.html")
        name = request.form.get("username", "").strip()
        ip = request.remote_addr or "?"
        pair = ("login", name.lower(), ip)
        if throttle.blocked({pair: 5, ("ip", ip): 30}):
            say("error", "Too many failed attempts. Wait 15 minutes and try again.")
            return render_template("login.html", username=name), 429
        user = one("SELECT * FROM users WHERE username = ?", name)
        valid = check_password_hash(user["password_hash"] if user else dummy_hash,
                                    request.form.get("password", ""))
        if not (valid and user and user["is_active"]):
            throttle.fail(pair, ("ip", ip))
            app.logger.warning("Failed sign-in for %r from %s", name[:60], ip)
            say("error", "Wrong username or password.")
            return render_template("login.html", username=name), 401
        throttle.clear(pair)
        if user["totp_secret"]:
            chosen = session.get("lang")
            session.clear()
            if chosen:
                session["lang"] = chosen
            session["pending"] = [user["id"], user["session_version"], int(time.time())]
            return redirect(url_for("login_code"))
        return sign_in(user)

    def code_step(secret, code, window):
        """The 30-second step whose code this is, searching `window` steps around now, or None."""
        totp, now = pyotp.TOTP(secret), int(time.time()) // 30
        if not re.fullmatch(r"[0-9]{6}", code):
            return None
        for offset in sorted(range(-window, window + 1), key=abs):
            if hmac.compare_digest(totp.generate_otp(now + offset), code):
                return now + offset
        return None

    def wrong_code_message(secret, code):
        """Tell apart a mistyped code from a clock that is off, which no retry can fix."""
        step = code_step(secret, code, CLOCK_SEARCH)
        if step is None:
            return Msg("That code is not valid. Enter the code shown now for Local-WoL and your user name.")
        minutes = max(1, round(abs(step - int(time.time()) // 30) * 30 / 60))
        ahead = step < int(time.time()) // 30
        span = Msg("{count} minutes", count=minutes) if minutes > 1 else Msg("1 minute")
        advice = Msg("Correct the time (on the NAS: Control Panel, System, Time; set it to synchronize "
                     "automatically) and try again.")
        if ahead:
            return Msg("The code is right, but the clock of the NAS is about {span} ahead of the clock of your "
                       "phone. {advice}", span=span, advice=advice)
        return Msg("The code is right, but the clock of the NAS is about {span} behind the clock of your "
                   "phone. {advice}", span=span, advice=advice)

    def use_totp(user, code):
        """Accept a current code once; the neighbouring steps absorb a small clock drift."""
        step = code_step(user["totp_secret"], code, 1)
        return step is not None and run(
            "UPDATE users SET totp_last_step = ? WHERE id = ? AND totp_last_step < ?",
            step, user["id"], step).rowcount == 1

    def use_recovery(user, code):
        for item in rows("SELECT * FROM recovery_codes WHERE user_id = ?", user["id"]):
            if check_password_hash(item["code_hash"], code):
                return run("DELETE FROM recovery_codes WHERE id = ?", item["id"]).rowcount == 1
        return False

    @app.route("/login/code", methods=["GET", "POST"])
    def login_code():
        uid, version, started = session.get("pending") or (0, 0, 0)
        user = one("SELECT * FROM users WHERE id = ? AND session_version = ? AND is_active = 1", uid, version)
        if not user or not user["totp_secret"] or time.time() - started > 300:
            session.pop("pending", None)
            return redirect(url_for("login"))
        if request.method == "GET":
            return render_template("login_code.html")
        key = ("code", uid)
        if throttle.blocked({key: 8}):
            say("error", "Too many wrong codes. Wait 15 minutes and try again.")
            return render_template("login_code.html"), 429
        code = re.sub(r"[\s-]", "", request.form.get("code", "")).lower()
        accepted = use_totp(user, code) if re.fullmatch(r"[0-9]{6}", code) else (
            len(code) == 10 and use_recovery(user, code))
        if not accepted:
            throttle.fail(key)
            if len(code) == 10:
                say("error", "That recovery code is not valid, or it was already used.")
            elif code_step(user["totp_secret"], code, 1) is not None:
                say("error", "This code was already used. Wait for the next one.")
            else:
                flash(i18n.tr(lang(), wrong_code_message(user["totp_secret"], code)), "error")
            return render_template("login_code.html"), 401
        throttle.clear(key)
        return sign_in(user)

    @app.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login"))

    # ---- account ----------------------------------------------------------

    def confirm_password(field="current"):
        key = ("confirm", g.user["id"])
        if throttle.blocked({key: 8}):
            say("error", "Too many failed attempts. Wait 15 minutes and try again.")
            return False
        if check_password_hash(g.user["password_hash"], request.form.get(field, "")):
            throttle.clear(key)
            return True
        throttle.fail(key)
        say("error", "The current password is wrong.")
        return False

    @app.route("/account/password", methods=["GET", "POST"])
    def password():
        if request.method == "POST":
            new = request.form.get("new", "")
            if not confirm_password():
                pass
            elif not MIN_PASSWORD <= len(new) <= 200:
                say("error", "The new password must have at least {count} characters.", count=MIN_PASSWORD)
            elif new != request.form.get("repeat"):
                say("error", "The two new passwords are different.")
            elif new == request.form.get("current"):
                say("error", "The new password must be different from the current one.")
            else:
                run("UPDATE users SET password_hash = ?, must_change = 0, session_version = session_version + 1 "
                    "WHERE id = ?", generate_password_hash(new), g.user["id"])
                session["sv"] = g.user["session_version"] + 1
                say("ok", "Password changed. Other devices have been signed out.")
                return redirect(url_for("index"))
        return render_template("password.html")

    @app.route("/account/2fa", methods=["GET", "POST"])
    def two_factor():
        user = g.user
        if request.method == "POST":
            action = request.form.get("action")
            if action == "start":
                if not user["totp_secret"] or confirm_password():
                    run("UPDATE users SET totp_pending = ? WHERE id = ?", pyotp.random_base32(), user["id"])
            elif action == "disable" and not cfg.require_2fa:
                if confirm_password():
                    run("UPDATE users SET totp_secret = NULL, totp_pending = NULL WHERE id = ?", user["id"])
                    run("DELETE FROM recovery_codes WHERE user_id = ?", user["id"])
                    say("ok", "Two-factor authentication is off.")
            elif action == "confirm" and user["totp_pending"]:
                code = re.sub(r"\s", "", request.form.get("code", ""))
                key = ("code", user["id"])
                step = code_step(user["totp_pending"], code, 1)
                if throttle.blocked({key: 8}):
                    say("error", "Too many wrong codes. Wait 15 minutes and try again.")
                elif step is None:
                    throttle.fail(key)
                    flash(i18n.tr(lang(), wrong_code_message(user["totp_pending"], code)), "error")
                else:
                    codes = [secrets.token_hex(5) for _ in range(8)]
                    hashes = [generate_password_hash(c) for c in codes]
                    with db.transaction(conn()):
                        run("UPDATE users SET totp_secret = totp_pending, totp_pending = NULL, "
                            "totp_last_step = ?, session_version = session_version + 1 WHERE id = ?",
                            step, user["id"])
                        run("DELETE FROM recovery_codes WHERE user_id = ?", user["id"])
                        conn().executemany("INSERT INTO recovery_codes (user_id, code_hash) VALUES (?, ?)",
                                           [(user["id"], h) for h in hashes])
                    session["sv"] = user["session_version"] + 1
                    g.user = one("SELECT * FROM users WHERE id = ?", user["id"])
                    return render_template("recovery.html", codes=[f"{c[:5]}-{c[5:]}" for c in codes])
            return redirect(url_for("two_factor"))
        if not user["totp_secret"] and not user["totp_pending"]:
            # Only if still empty: two pages opened together must show the same key.
            run("UPDATE users SET totp_pending = ? WHERE id = ? AND totp_pending IS NULL",
                pyotp.random_base32(), user["id"])
            user = one("SELECT * FROM users WHERE id = ?", user["id"])
        qr = None
        if user["totp_pending"]:
            uri = pyotp.TOTP(user["totp_pending"]).provisioning_uri(user["username"], issuer_name="Local-WoL")
            qr = segno.make(uri, error="m").svg_data_uri(scale=5, border=3, light="#fff")
        return render_template("two_factor.html", qr=qr, secret=user["totp_pending"],
                               clock=datetime.now(cfg.tz).strftime("%H:%M:%S"))

    @app.get("/account")
    def account():
        token = db.get_setting(conn(), "telegram_token")
        left = one("SELECT COUNT(*) n FROM recovery_codes WHERE user_id = ?", g.user["id"])["n"]
        separator = g.user["csv_separator"]
        named = next((k for k, v in forms.SEPARATORS.items() if v == separator), "custom" if separator else "")
        return render_template("account.html", separator=named, telegram_ready=bool(token), codes_left=left,
                               bot=db.get_setting(conn(), "telegram_bot"))

    @app.post("/account/preferences")
    def preferences():
        # An unknown value means automatic.
        language, look = request.form.get("lang", ""), request.form.get("theme", "")
        try:
            separator = forms.separator(request.form.get("csv_separator", ""), request.form.get("csv_custom", ""))
        except forms.Invalid as exc:
            say_error(exc)
            return redirect(url_for("account"))
        run("UPDATE users SET lang = ?, theme = ?, csv_separator = ? WHERE id = ?",
            language if language in i18n.LANGUAGES else "", look if look in THEMES else "", separator, g.user["id"])
        g.user = one("SELECT * FROM users WHERE id = ?", g.user["id"])
        say("ok", "Preferences saved.")
        return remember(redirect(url_for("account")), g.user)

    @app.post("/account/telegram")
    def account_telegram():
        token, action, uid = db.get_setting(conn(), "telegram_token"), request.form.get("action"), g.user["id"]
        try:
            if action == "disconnect":
                run("UPDATE users SET telegram_chat_id = NULL, telegram_code = NULL, telegram_error = '', "
                    "telegram_ok_at = NULL WHERE id = ?", uid)
                say("ok", "Telegram disconnected.")
            elif not token:
                say("error", "An administrator has to set up the Telegram bot first.")
            elif action == "start":
                run("UPDATE users SET telegram_code = ? WHERE id = ?", secrets.token_hex(8), uid)
            elif action == "finish" and g.user["telegram_code"]:
                chat = telegram.find_chat(token, g.user["telegram_code"])
                if chat:
                    telegram.call(token, "sendMessage", chat_id=chat, 
                                  text=_("Local-WoL is connected to this chat."))
                    run("UPDATE users SET telegram_chat_id = ?, telegram_code = NULL WHERE id = ?", chat, uid)
                    say("ok", "Telegram connected. You will receive every wake and its result.")
                else:
                    say("error", "No message from you yet. Open the bot, press Start, then try again.")
            elif action == "choose":
                choice = request.form.get("notify")
                run("UPDATE users SET notify = ? WHERE id = ?", choice if choice in NOTIFY else "", uid)
                say("ok", "Preferences saved.")
            elif action == "test" and g.user["telegram_chat_id"]:
                try:
                    telegram.call(token, "sendMessage", chat_id=g.user["telegram_chat_id"],
                                  text=_("Test message from Local-WoL."))
                except telegram.TelegramError as exc:
                    telegram.record(conn(), uid, exc)
                    raise
                telegram.record(conn(), uid)
                say("ok", "Test message sent.")
        except telegram.TelegramError as exc:
            say_error(exc)
        return redirect(url_for("account"))

    # ---- hosts ------------------------------------------------------------

    def own_host(host_id):
        return one("SELECT * FROM hosts WHERE id = ? AND user_id = ?", host_id, g.user["id"]) or abort(404)

    @app.get("/")
    def index():
        hosts = rows("SELECT * FROM hosts WHERE user_id = ? ORDER BY name COLLATE NOCASE", g.user["id"])
        groups = rows("SELECT p.*, COUNT(m.host_id) size FROM host_groups p LEFT JOIN group_members m "
                      "ON m.group_id = p.id WHERE p.user_id = ? GROUP BY p.id ORDER BY p.name", g.user["id"])
        return render_template("hosts.html", hosts=hosts, groups=groups)

    @app.get("/api/state")
    def state():
        hosts = rows("SELECT * FROM hosts WHERE user_id = ?", g.user["id"])
        wakes = {r["host_id"]: r for r in rows(
            "SELECT * FROM wake_log WHERE id IN (SELECT MAX(id) FROM wake_log WHERE user_id = ? "
            "AND host_id IS NOT NULL GROUP BY host_id)", g.user["id"])}
        online = statuses.check(hosts)
        now = int(time.time())
        answer = {}
        for item in hosts:
            wake = wakes.get(item["id"])
            # The cached check may be older than the wake that has just found the host on.
            just_on = wake and wake["outcome"] == "ok" and now - wake["finished_at"] <= statuses.ttl + 2
            status = online[item["id"]]
            answer[item["id"]] = {
                "online": status["online"] or bool(just_on), "error": i18n.tr(lang(), status["error"]),
                "resolved": status["ip"] if status["ip"] and status["ip"] != item["ip"] else None,
                "wake": wake and {
                "id": wake["id"], "outcome": wake["outcome"], "detail": result(wake["detail"]),
                "seconds": now - wake["created_at"]}}
        return jsonify(answer)

    @app.post("/hosts/<int:host_id>/wake")
    def wake(host_id):
        item = own_host(host_id)
        started = waker.start(conn(), item, "manual")
        if wants_json():
            return jsonify(started=started)
        say("ok", "Waking {name}." if started else "{name} is already being woken.", name=item["name"])
        return redirect(url_for("index"))

    def host_form(item, status=200):
        networks = net.attached_networks(cfg.interfaces)
        return render_template("host_form.html", item=item, networks=networks), status

    def routed_warning(item):
        networks = net.attached_networks(cfg.interfaces)
        if not item["ip"]:
            return
        try:
            ip = net.resolve(item["ip"])
        except net.UnknownName as exc:
            if item["check_method"] == "none":
                return
            say("warn", "{problem}, as seen from Local-WoL, so the online check will show it as off. Use the full "
                "name (for example pc.home.lan) or the IP address. See DNS in the guide.", problem=exc.text)
            return
        if networks and not item["broadcast"] and not net.is_attached(ip, networks):
            say("warn", "{name} is on a network Local-WoL is not attached to, so the packet will not reach it. "
                "Enter the broadcast address of that network and allow it on the router.", name=item["name"])

    def save_host(values, host_id=None):
        columns = list(values)
        if host_id:
            run(f"UPDATE hosts SET {', '.join(c + ' = ?' for c in columns)} WHERE id = ? AND user_id = ?",
                *values.values(), host_id, g.user["id"])
        else:
            run(f"INSERT INTO hosts (user_id, {', '.join(columns)}) VALUES (?{', ?' * len(columns)})",
                g.user["id"], *values.values())

    @app.route("/hosts/new", methods=["GET", "POST"])
    @app.route("/hosts/<int:host_id>", methods=["GET", "POST"])
    def edit_host(host_id=None):
        item = dict(own_host(host_id)) if host_id else {"port": 9, "check_method": "none"}
        if request.method == "GET":
            return host_form(item)
        try:
            values = forms.host(request.form)
            save_host(values, host_id)
        except forms.Invalid as exc:
            say_error(exc)
        except sqlite3.IntegrityError:
            say("error", "You already have a host with this MAC address.")
        else:
            say("ok", "{name} saved.", name=values["name"])
            routed_warning(values)
            return redirect(url_for("index"))
        return host_form({**request.form.to_dict(), "id": host_id}, 422)

    @app.post("/hosts/<int:host_id>/delete")
    def delete_host(host_id):
        item = own_host(host_id)
        with db.transaction(conn()):
            run("DELETE FROM hosts WHERE id = ?", item["id"])
            drop_empty_schedules()
        say("ok", "{name} deleted, also from groups and schedules.", name=item["name"])
        return redirect(url_for("index"))

    def drop_empty_schedules():
        run("DELETE FROM schedules WHERE user_id = ? AND id NOT IN (SELECT schedule_id FROM schedule_targets)",
            g.user["id"])

    # ---- groups -----------------------------------------------------------

    def own_group(group_id):
        return one("SELECT * FROM host_groups WHERE id = ? AND user_id = ?", group_id, g.user["id"]) or abort(404)

    def own_ids(field, table):
        """The chosen ids, all of which must belong to the user."""
        chosen = set(request.form.getlist(field, type=int))
        found = {r["id"] for r in rows(f"SELECT id FROM {table} WHERE user_id = ?", g.user["id"])}
        return sorted(chosen) if chosen <= found else abort(404)

    @app.route("/groups/new", methods=["GET", "POST"])
    @app.route("/groups/<int:group_id>", methods=["GET", "POST"])
    def edit_group(group_id=None):
        item = dict(own_group(group_id)) if group_id else {}
        members = {r["host_id"] for r in rows("SELECT host_id FROM group_members WHERE group_id = ?", group_id)}
        status = 200
        if request.method == "POST":
            name, members = " ".join(request.form.get("name", "").split()), own_ids("hosts", "hosts")
            try:
                if not 1 <= len(name) <= 60:
                    raise forms.Invalid("Name must have 1 to 60 characters")
                if not members:
                    raise forms.Invalid("Choose at least one host")
                with db.transaction(conn()):
                    if group_id:
                        run("UPDATE host_groups SET name = ? WHERE id = ?", name, group_id)
                        run("DELETE FROM group_members WHERE group_id = ?", group_id)
                    else:
                        group_id = run("INSERT INTO host_groups (user_id, name) VALUES (?, ?)",
                                       g.user["id"], name).lastrowid
                    conn().executemany("INSERT INTO group_members VALUES (?, ?)", [(group_id, h) for h in members])
                say("ok", "{name} saved.", name=name)
                return redirect(url_for("index"))
            except forms.Invalid as exc:
                say_error(exc)
            except sqlite3.IntegrityError:
                say("error", "You already have a group with this name.")
            item, status = {**item, "name": name}, 422
        hosts = rows("SELECT id, name FROM hosts WHERE user_id = ? ORDER BY name COLLATE NOCASE", g.user["id"])
        if not hosts:
            return redirect(url_for("index"))
        return render_template("group_form.html", item=item, hosts=hosts, members=members), status

    @app.post("/groups/<int:group_id>/wake")
    def wake_group(group_id):
        group = own_group(group_id)
        hosts = rows("SELECT h.* FROM hosts h JOIN group_members m ON m.host_id = h.id WHERE m.group_id = ? "
                     "ORDER BY h.name COLLATE NOCASE", group_id)
        started = waker.start_many(conn(), hosts, "manual") if hosts else 0
        if started:
            say("ok", "Waking {name}, hosts: {count}.", name=group["name"], count=started)
        elif hosts:
            say("ok", "{name} is already being woken.", name=group["name"])
        else:
            say("warn", "{name} has no hosts.", name=group["name"])
        return redirect(url_for("index"))

    @app.post("/groups/<int:group_id>/delete")
    def delete_group(group_id):
        group = own_group(group_id)
        with db.transaction(conn()):
            run("DELETE FROM host_groups WHERE id = ?", group_id)
            drop_empty_schedules()
        say("ok", "Group {name} deleted. Its hosts are still in the list.", name=group["name"])
        return redirect(url_for("index"))

    def csv_separator():
        return g.user["csv_separator"] or (";" if lang() == "it" else ",")

    @app.get("/hosts.csv")
    def export():
        data = rows("SELECT * FROM hosts WHERE user_id = ? ORDER BY name COLLATE NOCASE", g.user["id"])
        return Response(forms.export_csv(data, csv_separator()), mimetype="text/csv",
                        headers={"Content-Disposition": "attachment; filename=wol-hosts.csv"})

    @app.route("/hosts/import", methods=["GET", "POST"])
    def import_hosts():
        if request.method == "POST":
            upload = request.files.get("file")
            try:
                if not upload or not upload.filename:
                    raise forms.Invalid("Choose a CSV file")
                current = rows("SELECT * FROM hosts WHERE user_id = ?", g.user["id"])
                items = forms.import_csv(upload.read(), {h["mac"]: h for h in current},
                                         g.user["csv_separator"])
            except forms.Invalid as exc:
                say_error(exc)
                return render_template("import.html", fields=forms.FIELDS, separator=csv_separator()), 422
            added = updated = 0
            with db.transaction(conn()):
                for values in items:
                    old = one("SELECT id FROM hosts WHERE user_id = ? AND mac = ?", g.user["id"], values["mac"])
                    save_host(values, old and old["id"])
                    added, updated = added + (not old), updated + bool(old)
            say("ok", "Import finished: {added} added, {updated} updated.", added=added, updated=updated)
            return redirect(url_for("index"))
        return render_template("import.html", fields=forms.FIELDS, separator=csv_separator())

    # ---- schedules --------------------------------------------------------

    def own_schedule(item_id):
        return one("SELECT * FROM schedules WHERE id = ? AND user_id = ?", item_id, g.user["id"]) or abort(404)

    @app.get("/schedules")
    def schedules():
        names = {}
        for row in rows("SELECT t.schedule_id, h.name host, p.name grp FROM schedule_targets t "
                        "JOIN schedules s ON s.id = t.schedule_id LEFT JOIN hosts h ON h.id = t.host_id "
                        "LEFT JOIN host_groups p ON p.id = t.group_id WHERE s.user_id = ? "
                        "ORDER BY p.name IS NULL, p.name, h.name COLLATE NOCASE", g.user["id"]):
            names.setdefault(row["schedule_id"], []).append(
                _("group {name}", name=row["grp"]) if row["grp"] is not None else row["host"])
        items = [{**dict(s), "targets": ", ".join(names.get(s["id"], []))} for s in rows(
            "SELECT * FROM schedules WHERE user_id = ? ORDER BY run_time, id", g.user["id"])]
        has_hosts = one("SELECT 1 FROM hosts WHERE user_id = ?", g.user["id"])
        return render_template("schedules.html", items=items, has_hosts=has_hosts,
                               now=datetime.now(cfg.tz).strftime("%H:%M"))

    @app.route("/schedules/new", methods=["GET", "POST"])
    @app.route("/schedules/<int:item_id>", methods=["GET", "POST"])
    def edit_schedule(item_id=None):
        item = dict(own_schedule(item_id)) if item_id else {"kind": "weekly", "days": "01234"}
        targets = rows("SELECT host_id, group_id FROM schedule_targets WHERE schedule_id = ?", item_id)
        chosen = [r["host_id"] for r in targets], [r["group_id"] for r in targets]
        status = 200
        if request.method == "POST":
            days = "".join(request.form.getlist("days"))
            chosen = own_ids("hosts", "hosts"), own_ids("groups", "host_groups")
            try:
                if not any(chosen):
                    raise forms.Invalid("Choose at least one host or group")
                values = {"enabled": 1, **forms.schedule(request.form, days, cfg.tz)}
                with db.transaction(conn()):
                    if item_id:
                        run(f"UPDATE schedules SET {', '.join(c + ' = ?' for c in values)} WHERE id = ?",
                            *values.values(), item_id)
                        run("DELETE FROM schedule_targets WHERE schedule_id = ?", item_id)
                    else:
                        item_id = run(f"INSERT INTO schedules (user_id, {', '.join(values)}) "
                                      f"VALUES (?{', ?' * len(values)})", g.user["id"], *values.values()).lastrowid
                    conn().executemany("INSERT INTO schedule_targets VALUES (?, ?, ?)",
                                       [(item_id, h, None) for h in chosen[0]] +
                                       [(item_id, None, p) for p in chosen[1]])
                say("ok", "Schedule saved.")
                return redirect(url_for("schedules"))
            except forms.Invalid as exc:
                say_error(exc)
                item, status = {**request.form.to_dict(), "days": days, "id": item_id}, 422
        hosts = rows("SELECT id, name FROM hosts WHERE user_id = ? ORDER BY name COLLATE NOCASE", g.user["id"])
        if not hosts:
            return redirect(url_for("schedules"))
        groups = rows("SELECT id, name FROM host_groups WHERE user_id = ? ORDER BY name", g.user["id"])
        return render_template("schedule_form.html", item=item, hosts=hosts, groups=groups, chosen=chosen,
                               today=datetime.now(cfg.tz).date().isoformat()), status

    @app.post("/schedules/<int:item_id>/toggle")
    def toggle_schedule(item_id):
        item = own_schedule(item_id)
        if item["enabled"]:
            run("UPDATE schedules SET enabled = 0 WHERE id = ?", item_id)
        elif item["kind"] == "once":
            say("warn", "Choose a new date to use this schedule again.")
            return redirect(url_for("edit_schedule", item_id=item_id))
        else:
            run("UPDATE schedules SET enabled = 1, last_run = ? WHERE id = ?",
                forms.last_run_for(item["run_time"], cfg.tz), item_id)
        return redirect(url_for("schedules"))

    @app.post("/schedules/<int:item_id>/delete")
    def delete_schedule(item_id):
        own_schedule(item_id)
        run("DELETE FROM schedules WHERE id = ?", item_id)
        say("ok", "Schedule deleted.")
        return redirect(url_for("schedules"))

    # ---- history ----------------------------------------------------------

    @app.get("/history")
    def history():
        before = request.args.get("before", 2 ** 62, type=int)
        items = rows("SELECT * FROM wake_log WHERE user_id = ? AND id < ? ORDER BY id DESC LIMIT ?",
                     g.user["id"], min(before, 2 ** 62), PAGE + 1)
        return render_template("history.html", items=items[:PAGE],
                               older=items[PAGE - 1]["id"] if len(items) > PAGE else None)

    # ---- administration ---------------------------------------------------

    @app.get("/admin/users")
    def users():
        return render_template("users.html", items=rows("SELECT * FROM users ORDER BY username COLLATE NOCASE"))

    @app.post("/admin/users/new")
    def new_user():
        name = request.form.get("username", "").strip()
        if not re.fullmatch(r"[A-Za-z0-9._@-]{2,40}", name):
            say("error", "The username must have 2 to 40 letters, digits or . _ - @")
            return redirect(url_for("users"))
        secret = db.temporary_password()
        try:
            db.create_user(conn(), name, secret, bool(request.form.get("is_admin")))
        except sqlite3.IntegrityError:
            say("error", "The username {name} is already in use.", name=name)
            return redirect(url_for("users"))
        return render_template("temp_password.html", name=name, secret=secret, created=True)

    @app.post("/admin/users/<int:user_id>/<action>")
    def change_user(user_id, action):
        target = one("SELECT * FROM users WHERE id = ?", user_id) or abort(404)
        name = target["username"]
        if user_id == g.user["id"]:
            say("error", "You cannot change your own account here. Use the Account page.")
        elif action == "reset":
            secret = db.temporary_password()
            run("UPDATE users SET password_hash = ?, must_change = 1, session_version = session_version + 1 "
                "WHERE id = ?", generate_password_hash(secret), user_id)
            return render_template("temp_password.html", name=name, secret=secret, created=False)
        elif action == "reset-2fa":
            with db.transaction(conn()):
                run("UPDATE users SET totp_secret = NULL, totp_pending = NULL, "
                    "session_version = session_version + 1 WHERE id = ?", user_id)
                run("DELETE FROM recovery_codes WHERE user_id = ?", user_id)
            say("ok", "Authenticator removed for {name}.", name=name)
        elif action == "active":
            run("UPDATE users SET is_active = 1 - is_active, session_version = session_version + 1 WHERE id = ?",
                user_id)
            say("ok", "{name} disabled." if target["is_active"] else "{name} enabled.", name=name)
        elif action == "admin":
            run("UPDATE users SET is_admin = 1 - is_admin WHERE id = ?", user_id)
            say("ok", "{name} is no longer an administrator." if target["is_admin"]
                else "{name} is now an administrator.", name=name)
        elif action == "delete":
            run("DELETE FROM users WHERE id = ?", user_id)
            say("ok", "{name} deleted, with all their hosts, schedules and history.", name=name)
        else:
            abort(404)
        return redirect(url_for("users"))

    @app.route("/admin/settings", methods=["GET", "POST"])
    def settings():
        if request.method == "POST":
            token = request.form.get("token", "").strip()
            try:
                if request.form.get("action") == "remove":
                    token = bot = ""
                elif not re.fullmatch(r"[0-9]{5,20}:[A-Za-z0-9_-]{20,100}", token):
                    raise telegram.TelegramError("That does not look like a bot token from BotFather")
                else:
                    bot = telegram.call(token, "getMe")["username"]
            except telegram.TelegramError as exc:
                say_error(exc)
            else:
                if bot != db.get_setting(conn(), "telegram_bot"):
                    # A different bot cannot write to chats opened with the old one.
                    run("UPDATE users SET telegram_chat_id = NULL, telegram_code = NULL")
                db.set_setting(conn(), "telegram_problem", "")
                db.set_setting(conn(), "telegram_token", token)
                db.set_setting(conn(), "telegram_bot", bot)
                say("ok", "Telegram bot @{bot} saved." if bot else "Telegram bot removed.", bot=bot)
            return redirect(url_for("settings"))
        when_, _sep, problem = db.get_setting(conn(), "telegram_problem").partition(" ")
        return render_template("settings.html", problem=problem, problem_at=int(when_ or 0),
                               bot=db.get_setting(conn(), "telegram_bot"),
                               ping_works=net.is_online("ping", "127.0.0.1", None),
                               networks=net.attached_networks(cfg.interfaces))

    @app.route("/admin/backup", methods=["GET", "POST"])
    def backup_page():
        conf, status = backup.settings(conn(), cfg), 200
        if request.method == "POST":
            if request.form.get("action") == "now":
                if backups.run_in_background():
                    say("ok", "Backup started. Reload this page in a few seconds to see the result.")
                else:
                    say("warn", "A backup is already in progress.")
                return redirect(url_for("backup_page"))
            try:
                values = backup.validate(request.form, conf, cfg)
                # A backup holds the data of every user: whoever finds this page open must not send it elsewhere.
                if confirm_password():
                    backup.save(conn(), values)
                    say("ok", "Backup settings saved.")
                    return redirect(url_for("backup_page"))
            except backup.BackupError as exc:
                say_error(exc)
            saved = {key: bool(conf[key]) for key in backup.SECRETS}
            conf = {**{key: request.form.get(key, "") for key in backup.DEFAULTS}, **saved}
            status = 422
        due = None
        if conf["enabled"] and status == 200:
            now = datetime.now(cfg.tz)
            day = now.date()
            while (at := slot(day.isoformat(), conf["time"], cfg.tz)) <= now or \
                    conf["day"] not in ("", str(day.weekday())):
                day += timedelta(days=1)
            due = int(at.timestamp())
        return render_template("backup.html", conf=conf, last=backup.last(conn()), running=backups.running, due=due,
                               default_folder=backup.default_folder(cfg), mount=cfg.backup_mount), status

    return app
