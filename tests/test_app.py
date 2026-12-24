import io
import os
import re
import socket
import ssl
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pyotp
import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))
from localwol import db, forms, net, telegram, tls  # noqa: E402
from localwol.config import Config  # noqa: E402
from localwol.web import create_app  # noqa: E402

PW = "correct horse battery"
HOST = dict(name="PC", mac="00-11-22-AA-BB-CC", ip="", broadcast="", port="9", check_method="none")


@pytest.fixture
def app(tmp_path):
    cfg = Config(data_dir=str(tmp_path), admin_password=PW, require_2fa=False, cookie_secure=False,
                 background=False, tz_name="Europe/Rome", wake_timeout=2, trust_proxy=False)
    app = create_app(cfg)
    app.cfg, app.waker.poll = cfg, 0.1
    with db.session(cfg.db_path) as c:
        c.execute("UPDATE users SET must_change = 0")
        for name in ("ann", "bob"):
            db.create_user(c, name, PW)
        c.execute("UPDATE users SET must_change = 0")
    return app


class Browser:
    def __init__(self, app, name=None):
        self.c = app.test_client()
        if name:
            assert self.login(name).status_code == 302

    def get(self, url):
        return self.c.get(url)

    def post(self, url, follow=False, **data):
        self.c.get("/login")
        with self.c.session_transaction() as s:
            if "csrf" not in s:
                s["csrf"] = "t"
            data["csrf"] = s["csrf"]
        return self.c.post(url, data=data, follow_redirects=follow)

    def login(self, name, password=PW):
        return self.post("/login", username=name, password=password)


def q(app, sql, *args):
    with db.session(app.cfg.db_path) as c:
        return [dict(r) for r in c.execute(sql, args).fetchall()]


def finished(app, seconds=5):
    end = time.time() + seconds
    while time.time() < end:
        logs = q(app, "SELECT * FROM wake_log ORDER BY id")
        if logs and all(r["outcome"] != "pending" for r in logs):
            return logs
        time.sleep(0.05)
    raise AssertionError("wake did not finish")


def test_pages_render(app):
    b = Browser(app, "local-admin")
    b.post("/hosts/new", **HOST)
    b.post("/schedules/new", hosts=1, kind="weekly", days="0", run_time="07:30")
    for url in ("/", "/hosts/new", "/hosts/1", "/hosts/import", "/hosts.csv", "/schedules", "/schedules/new",
                "/schedules/1", "/history", "/account", "/account/password", "/account/2fa", "/admin/users",
                "/admin/settings", "/api/state", "/healthz"):
        assert b.get(url).status_code == 200, url
    assert b.get("/nope").status_code == 404


def test_users_are_isolated(app):
    ann, bob = Browser(app, "ann"), Browser(app, "bob")
    ann.post("/hosts/new", **HOST)
    ann.post("/schedules/new", hosts=1, kind="weekly", days="0", run_time="07:30")
    for other in (bob, Browser(app, "local-admin")):
        assert b"PC" not in other.get("/").data
        assert other.get("/api/state").json == {}
        assert other.get("/hosts/1").status_code == 404
        for url in ("/hosts/1", "/hosts/1/wake", "/hosts/1/delete", "/schedules/1/toggle", "/schedules/1/delete"):
            assert other.post(url, **HOST).status_code == 404, url
        assert other.post("/schedules/new", hosts=1, kind="weekly", days="0",
                          run_time="07:30").status_code == 404
    assert bob.get("/admin/users").status_code == 403
    assert bob.post("/admin/users/new", username="eve").status_code == 403
    assert len(q(app, "SELECT * FROM hosts")) == 1


def test_csrf_and_signed_out(app):
    b = Browser(app, "ann")
    assert b.c.post("/hosts/new", data=HOST).status_code == 400
    assert app.test_client().get("/").location.endswith("/login")
    assert app.test_client().get("/api/state").status_code == 401


def test_login_throttle(app):
    b = Browser(app)
    for _ in range(5):
        assert b.login("ann", "wrong").status_code == 401
    assert b.login("ann").status_code == 429
    assert Browser(app).login("bob").status_code == 302


def test_first_access_and_2fa(app):
    app.cfg.require_2fa = True
    admin = Browser(app)
    # The admin has no authenticator yet, so must enrol before anything else.
    admin.login("local-admin")
    assert admin.get("/").location.endswith("/account/2fa")
    page = admin.get("/account/2fa").text
    secret = re.search(r'class="secret">(\w+)<', page).group(1)
    assert b"not valid" in admin.post("/account/2fa", follow=True, action="confirm", code="000000").data
    done = admin.post("/account/2fa", action="confirm", code=pyotp.TOTP(secret).now()).text
    recovery = re.findall(r"<code>(\w{5}-\w{5})</code>", done)
    assert len(recovery) == 8
    page = admin.post("/admin/users/new", username="carl").text
    temp = re.search(r'class="secret">([\w-]+)<', page).group(1)

    carl = Browser(app)
    carl.login("carl", temp)
    assert carl.get("/").location.endswith("/account/password")
    carl.post("/account/password", current=temp, new=PW, repeat=PW)
    assert carl.get("/").location.endswith("/account/2fa")

    again = Browser(app)
    assert again.login("local-admin").location.endswith("/login/code")
    assert again.get("/").location.endswith("/login")
    # The code used to enrol cannot be used again; the next one works at once, and only once.
    assert again.post("/login/code", code=pyotp.TOTP(secret).now()).status_code == 401
    following = pyotp.TOTP(secret).at(time.time() + 30)
    assert again.post("/login/code", code=following).status_code == 302
    assert again.get("/").status_code == 200
    for expected in (302, 401):
        other = Browser(app)
        other.login("local-admin")
        assert other.post("/login/code", code=recovery[0]).status_code == expected


def test_reset_signs_out(app):
    admin, bob = Browser(app, "local-admin"), Browser(app, "bob")
    uid = q(app, "SELECT id FROM users WHERE username = 'bob'")[0]["id"]
    assert bob.get("/").status_code == 200
    admin.post(f"/admin/users/{uid}/active")
    assert bob.get("/").status_code == 302
    assert bob.login("bob").status_code == 401
    admin.post(f"/admin/users/{uid}/delete")
    assert not q(app, "SELECT 1 FROM users WHERE id = ?", uid)
    me = q(app, "SELECT id FROM users WHERE username = 'local-admin'")[0]["id"]
    admin.post(f"/admin/users/{me}/delete")
    assert q(app, "SELECT 1 FROM users WHERE id = ?", me)


def test_real_packet(app):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind(("127.0.0.1", 0))
        sock.settimeout(3)
        b = Browser(app, "ann")
        # Loopback is refused by the form, so point the stored host at the listener directly.
        assert b.post("/hosts/new", **{**HOST, "broadcast": "127.0.0.1"}).status_code == 422
        b.post("/hosts/new", **{**HOST, "broadcast": ""})
        with db.session(app.cfg.db_path) as c:
            c.execute("UPDATE hosts SET broadcast = '127.0.0.1', port = ?", (sock.getsockname()[1],))
        b.post("/hosts/1/wake")
        assert sock.recv(200) == b"\xff" * 6 + bytes.fromhex("001122aabbcc") * 16
    assert finished(app)[0]["outcome"] == "sent"


def test_outcomes_and_notifications(app, monkeypatch):
    messages, answers = [], iter([])
    monkeypatch.setattr(telegram, "notify", lambda token, chat, text: messages.append((token, chat, text)))
    monkeypatch.setattr(net, "send_magic", lambda *a: ["10.0.0.255"])
    monkeypatch.setattr(net, "is_online", lambda *a: next(answers))
    b = Browser(app, "ann")
    b.post("/hosts/new", **{**HOST, "broadcast": "", "ip": "10.0.0.5", "check_method": "ping"})
    with db.session(app.cfg.db_path) as c:
        db.set_setting(c, "telegram_token", "T")
        c.execute("UPDATE users SET telegram_chat_id = '42' WHERE username = 'ann'")
    for sequence, outcome, count in (([False, False, True], "ok", 2), ([True], "ok", 1),
                                     ([False] * 99, "ko", 2)):
        messages.clear()
        answers = iter(sequence)
        b.post("/hosts/1/wake")
        if len(sequence) > 1:
            b.post("/hosts/1/wake")  # a second press while waking is ignored
        assert finished(app)[-1]["outcome"] == outcome
        time.sleep(0.1)
        assert len(messages) == count and messages[-1][:2] == ("T", "42")
        assert outcome.upper() in messages[-1][2]
    assert len(q(app, "SELECT 1 FROM wake_log")) == 3


def test_send_failure_is_ko(app, monkeypatch):
    def fail(*_):
        raise OSError("10.9.9.255: Network is unreachable")
    monkeypatch.setattr(net, "send_magic", fail)
    b = Browser(app, "ann")
    b.post("/hosts/new", **{**HOST, "broadcast": ""})
    b.post("/hosts/1/wake")
    log = finished(app)[0]
    assert log["outcome"] == "ko" and "unreachable" in log["detail"]


def test_scheduler(app, monkeypatch):
    started = []
    monkeypatch.setattr(app.waker, "start", lambda conn, host, source: started.append(host["name"]))
    b = Browser(app, "ann")
    b.post("/hosts/new", **{**HOST, "broadcast": ""})
    b.post("/schedules/new", hosts=1, kind="weekly", days="0", run_time="07:30")
    tz = app.cfg.tz
    monday = datetime(2030, 1, 7, 7, 30, 5, tzinfo=tz)
    tick = app.scheduler.tick
    tick(monday - timedelta(minutes=1)); tick(monday - timedelta(days=1)); assert not started
    tick(monday); tick(monday + timedelta(seconds=10)); assert len(started) == 1
    tick(monday + timedelta(days=7)); assert len(started) == 2
    tick(monday + timedelta(days=14, minutes=6)); assert len(started) == 2  # too late: skipped
    b.post("/schedules/new", hosts=1, kind="once", run_date="2030-02-01", run_time="10:00")
    b.post("/schedules/new", hosts=1, kind="once", run_date="2030-02-02", run_time="10:00")
    tick(datetime(2030, 2, 1, 10, 0, 3, tzinfo=tz)); assert len(started) == 3
    tick(datetime(2030, 2, 1, 10, 0, 13, tzinfo=tz)); assert len(started) == 3
    tick(datetime(2030, 2, 3, 12, 0, tzinfo=tz)); assert len(started) == 3
    assert q(app, "SELECT detail FROM wake_log")[0]["detail"].startswith("Missed")
    assert b.post("/schedules/new", hosts=1, kind="once", run_date="2020-01-01",
                  run_time="10:00").status_code == 422


def test_csv(app):
    b = Browser(app, "ann")
    good = "name;mac;ip;notes\r\n=PC;001122aabbcc;10.0.0.5;città\r\nNAS;00:11:22:aa:bb:cd;;\r\n"
    send = lambda text: b.post("/hosts/import", follow=True, file=(io.BytesIO(text.encode()), "h.csv"))
    assert b"2 added, 0 updated" in send(good).data
    exported = b.get("/hosts.csv").text
    assert "'=PC" in exported
    assert b"0 added, 2 updated" in send(exported).data
    assert {r["name"] for r in q(app, "SELECT name FROM hosts")} == {"=PC", "NAS"}
    bad = send("name,mac\nOK,00:11:22:aa:bb:ff\nKO,zz\n")
    assert b"line 3" in bad.data and len(q(app, "SELECT 1 FROM hosts")) == 2


def test_csv_keeps_missing_columns(app):
    b = Browser(app, "ann")
    b.post("/hosts/new", **{**HOST, "ip": "10.0.0.5", "check_method": "tcp", "check_port": "22", "notes": "keep"})
    b.post("/hosts/import", file=(io.BytesIO(b"name,mac\nPC2,001122AABBCC\n"), "h.csv"))
    host = q(app, "SELECT * FROM hosts")[0]
    assert (host["name"], host["ip"], host["check_port"], host["notes"]) == ("PC2", "10.0.0.5", 22, "keep")
    b.post("/hosts/import", file=(io.BytesIO(b"name,mac,notes\nPC2,001122AABBCC,\n"), "h.csv"))
    assert q(app, "SELECT notes FROM hosts")[0]["notes"] == ""


def test_huge_numbers_are_not_found(app):
    b, huge = Browser(app, "ann"), "9" * 25
    for url in (f"/hosts/{huge}", f"/schedules/{huge}", f"/history?before=-{huge}"):
        assert b.get(url).status_code == 404, url
    assert b.post(f"/hosts/{huge}/wake").status_code == 404


def test_abandoned_authenticator_change(app):
    b = Browser(app, "ann")
    secret = pyotp.random_base32()
    with db.session(app.cfg.db_path) as c:
        c.execute("UPDATE users SET totp_secret = ? WHERE username = 'ann'", (secret,))
    b.post("/account/2fa", action="start", current=PW)
    assert b"svg" in b.get("/account/2fa").data
    b.login("ann")
    b.post("/login/code", code=pyotp.TOTP(secret).now())
    user = q(app, "SELECT * FROM users WHERE username = 'ann'")[0]
    assert user["totp_secret"] == secret and user["totp_pending"] is None


def test_notification_failure_keeps_result(app, monkeypatch):
    def broken(*_):
        raise RuntimeError("boom")
    answers = iter([False, True])
    monkeypatch.setattr(telegram, "notify", broken)
    monkeypatch.setattr(net, "send_magic", lambda *a: ["10.0.0.255"])
    monkeypatch.setattr(net, "is_online", lambda *a: next(answers))
    b = Browser(app, "ann")
    b.post("/hosts/new", **{**HOST, "ip": "10.0.0.5", "check_method": "ping"})
    b.post("/hosts/1/wake")
    assert finished(app)[0]["outcome"] == "ok"


def test_data_from_first_version(tmp_path):
    cfg = Config(data_dir=str(tmp_path), background=False)
    db.init(cfg)
    (tmp_path / "localwol.db").rename(tmp_path / "wolpanel.db")
    with db.session(str(tmp_path / "wolpanel.db")) as c:
        db.create_user(c, "old", PW)
    db.init(cfg)
    with db.session(cfg.db_path) as c:
        assert c.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 2


@pytest.mark.parametrize("start", [datetime(2027, 3, 27, 23, 0), datetime(2027, 10, 30, 22, 0)])
def test_daylight_saving_runs_once(app, monkeypatch, start):
    started = []
    monkeypatch.setattr(app.waker, "start", lambda *_: started.append(1))
    b = Browser(app, "ann")
    b.post("/hosts/new", **HOST)
    b.post("/schedules/new", hosts=1, kind="weekly", days="6", run_time="02:30")
    for minute in range(12 * 60):
        app.scheduler.tick((start.replace(tzinfo=timezone.utc) + timedelta(minutes=minute)).astimezone(app.cfg.tz))
    assert len(started) == 1


def test_status_is_on_right_after_wake(app, monkeypatch):
    on = [False]
    monkeypatch.setattr(net, "is_online", lambda *_: on[0])
    monkeypatch.setattr(net, "send_magic", lambda *_: ["10.0.0.255"])
    b = Browser(app, "ann")
    b.post("/hosts/new", **{**HOST, "ip": "10.0.0.5", "check_method": "ping"})
    assert b.get("/api/state").json["1"]["online"] is False
    b.post("/hosts/1/wake")
    time.sleep(0.2)
    on[0] = True
    finished(app)
    assert b.get("/api/state").json["1"]["online"] is True


def test_session_expires(app):
    b = Browser(app, "ann")
    assert b.get("/").status_code == 200
    with b.c.session_transaction() as s:
        s["since"] -= app.cfg.session_hours * 3600
    assert b.get("/api/state").status_code == 401
    # A button pressed on a page left open leads to the sign-in page.
    assert b.c.post("/hosts/1/wake").location.endswith("/login")
    assert b.c.post("/hosts/1/wake", headers={"Accept": "application/json"}).status_code == 401


def test_https_and_stop(tmp_path):
    env = {**os.environ, "DATA_DIR": str(tmp_path), "PORT": "18099", "HTTP_REDIRECT_PORT": "18098",
           "PYTHONUNBUFFERED": "1"}
    process = subprocess.Popen([sys.executable, "-m", "localwol"], env=env, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True, cwd=Path(__file__).parents[1])
    while "Booting worker" not in process.stdout.readline():
        assert process.poll() is None
    context = ssl.create_default_context(cafile=tmp_path / "tls" / "generated.crt")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}),
                                         urllib.request.HTTPSHandler(context=context))
    for _ in range(50):
        try:
            # The generated certificate is valid for the address, and http leads to https.
            answer = opener.open("http://127.0.0.1:18098/", timeout=5)
            break
        except OSError:
            time.sleep(0.1)
    assert answer.url == "https://127.0.0.1:18099/login"
    assert subprocess.run([sys.executable, "-m", "localwol.healthcheck"], env=env,
                          cwd=Path(__file__).parents[1]).returncode == 0
    process.terminate()
    assert process.wait(timeout=3) == 0
    process.stdout.close()


@pytest.mark.parametrize("value, expected", [(None, "local-admin"), ("", "local-admin"), (" boss ", "boss")])
def test_first_administrator_name(tmp_path, monkeypatch, value, expected):
    monkeypatch.delenv("ADMIN_USERNAME", raising=False)
    if value is not None:
        monkeypatch.setenv("ADMIN_USERNAME", value)
    cfg = Config(data_dir=str(tmp_path), background=False)
    db.init(cfg)
    db.init(cfg)  # a restart must not add another account
    with db.session(cfg.db_path) as c:
        assert [tuple(r) for r in c.execute("SELECT username, is_admin FROM users")] == [(expected, 1)]


def test_certificate_is_kept_until_addresses_change(tmp_path):
    read = lambda: (tmp_path / "tls" / "generated.crt").read_text()
    tls.files(str(tmp_path), ["192.168.1.50"], "wol.lan")
    first = read()
    tls.files(str(tmp_path), ["192.168.1.50"], "wol.lan")
    assert read() == first
    tls.files(str(tmp_path), ["192.168.1.51"], "wol.lan")
    assert read() != first
    assert (tmp_path / "tls" / "generated.key").stat().st_mode & 0o077 == 0
    for name in ("custom.crt", "custom.key"):
        (tmp_path / "tls" / name).write_text("x")
    assert tls.files(str(tmp_path), [])[0].endswith("custom.crt")


def test_second_start_explains_missing_password(tmp_path, capsys):
    cfg = Config(data_dir=str(tmp_path), background=False)
    db.init(cfg)
    assert "Temporary password" in capsys.readouterr().out
    db.init(cfg)
    out = capsys.readouterr().out
    assert "Temporary password" not in out and "Administrators: local-admin" in out and "reset-user" in out


def test_reset_command(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    from localwol import cli
    assert cli.main(["reset-user", "local-admin"]) == 1  # no data yet
    cfg = Config(data_dir=str(tmp_path), background=False)
    db.init(cfg)
    with db.session(cfg.db_path) as c:
        c.execute("UPDATE users SET totp_secret = 'X', must_change = 0")
    capsys.readouterr()
    assert cli.main(["reset-user", "admin"]) == 1
    assert "local-admin (administrator)" in capsys.readouterr().out
    assert cli.main(["reset-user", "local-admin"]) == 0
    password = re.search(r"local-admin: (\S+)", capsys.readouterr().out).group(1)
    with db.session(cfg.db_path) as c:
        user = c.execute("SELECT * FROM users").fetchone()
    assert user["totp_secret"] is None and user["must_change"] == 1
    app = create_app(Config(data_dir=str(tmp_path), background=False, cookie_secure=False))
    assert Browser(app).login("local-admin", password).status_code == 302


def test_sign_in_right_after_enrolling(app):
    app.cfg.require_2fa = True
    b = Browser(app)
    b.login("ann")
    secret = re.search(r'class="secret">(\w+)<', b.get("/account/2fa").text).group(1)
    # A second page opened at the same time shows the same key.
    assert secret in Browser(app, "ann").get("/account/2fa").text
    b.post("/account/2fa", action="confirm", code=pyotp.TOTP(secret).now())
    again = Browser(app)
    again.login("ann")
    assert b"already used" in again.post("/login/code", follow=True, code=pyotp.TOTP(secret).now()).data
    assert again.post("/login/code", code=pyotp.TOTP(secret).at(time.time() + 30)).status_code == 302


@pytest.mark.parametrize("shift, words", [(300, "behind"), (-300, "ahead of")])
def test_clock_difference_is_explained(app, shift, words):
    app.cfg.require_2fa = True
    b = Browser(app)
    b.login("bob")
    secret = re.search(r'class="secret">(\w+)<', b.get("/account/2fa").text).group(1)
    page = b.post("/account/2fa", follow=True, action="confirm", code=pyotp.TOTP(secret).at(time.time() + shift))
    assert f"about 5 minutes {words}".encode() in page.data
    assert q(app, "SELECT totp_secret FROM users WHERE username = 'bob'")[0]["totp_secret"] is None
    assert secret in page.text  # the same key: the code in the app stays valid once the time is fixed


def test_host_names(app, monkeypatch):
    def lookup(name, *_):
        if name == "pc.home.lan":
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.168.1.20", 0))]
        if name == "loop.home.lan":
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 0))]
        raise socket.gaierror(-2, "Name or service not known")
    probed = []
    monkeypatch.setattr(socket, "getaddrinfo", lookup)
    monkeypatch.setattr(net, "is_online", lambda method, ip, port: probed.append(ip) or True)
    b = Browser(app, "ann")
    for n, name in enumerate(("PC.Home.Lan.", "gone.home.lan", "loop.home.lan")):
        b.post("/hosts/new", **{**HOST, "mac": f"00:11:22:33:44:5{n}", "ip": name, "check_method": "ping"})
    assert [h["ip"] for h in q(app, "SELECT ip FROM hosts ORDER BY id")] == ["pc.home.lan", "gone.home.lan",
                                                                           "loop.home.lan"]
    state = b.get("/api/state").json
    assert state["1"] == {**state["1"], "online": True, "error": None, "resolved": "192.168.1.20"}
    assert state["2"]["online"] is False and "not known" in state["2"]["error"]
    assert state["3"]["online"] is False and "not a machine" in state["3"]["error"]
    assert probed == ["192.168.1.20"]
    for bad in ("pc office", "-pc.lan", "a" * 64 + ".lan", "localhost", "1.2.3", "192.168.1.300"):
        with pytest.raises(forms.Invalid):
            forms.host({**HOST, "ip": bad})


def test_wake_reports_unknown_name(app, monkeypatch):
    def lookup(*_):
        raise socket.gaierror(-2, "Name or service not known")
    monkeypatch.setattr(socket, "getaddrinfo", lookup)
    monkeypatch.setattr(net, "send_magic", lambda *_: ["10.0.0.255"])
    b = Browser(app, "ann")
    b.post("/hosts/new", **{**HOST, "ip": "gone.home.lan", "check_method": "tcp", "check_port": "22"})
    b.post("/hosts/1/wake")
    log = finished(app)[0]
    assert log["outcome"] == "ko" and "not known to the DNS" in log["detail"]


def test_missed_schedules_are_recorded_and_notified(app, monkeypatch):
    messages = []
    monkeypatch.setattr(telegram, "notify", lambda token, chat, text: messages.append(text))
    started = []
    monkeypatch.setattr(app.waker, "start", lambda *_: started.append(1))
    b = Browser(app, "ann")
    b.post("/hosts/new", **HOST)
    with db.session(app.cfg.db_path) as c:
        db.set_setting(c, "telegram_token", "T")
        c.execute("UPDATE users SET telegram_chat_id = '42' WHERE username = 'ann'")
    b.post("/schedules/new", hosts=1, kind="weekly", days="0123456", run_time="07:30")
    b.post("/schedules/new", hosts=1, kind="once", run_date="2030-03-02", run_time="08:00")
    tz, tick = app.cfg.tz, app.scheduler.tick
    tick(datetime(2030, 3, 1, 7, 0, tzinfo=tz))           # running, then stopped for three days
    tick(datetime(2030, 3, 4, 9, 0, tzinfo=tz))
    tick(datetime(2030, 3, 4, 9, 0, 10, tzinfo=tz))       # nothing is reported twice
    tick(datetime(2030, 3, 5, 7, 30, 5, tzinfo=tz))       # back to normal
    details = [r["detail"] for r in q(app, "SELECT detail FROM wake_log ORDER BY id")]
    assert len(details) == 2 and len(started) == 1
    assert any("Missed 4 wakes, from Fri 01 Mar 07:30 to Mon 04 Mar 07:30" in d for d in details)
    assert any("Missed the wake of Sat 02 Mar 08:00" in d for d in details)
    time.sleep(0.2)
    assert len(messages) == 2 and all(m.startswith("❌ KO PC (scheduled): Missed") for m in messages)
    assert q(app, "SELECT enabled FROM schedules WHERE kind = 'once'")[0]["enabled"] == 0


def test_validation():
    for change in ({"mac": "ff:ff:ff:ff:ff:ff"}, {"mac": "01:00:5e:00:00:01"}, {"port": "0"}, {"port": "٣"},
                   {"ip": "1.2.3"}, {"check_method": "ping"}, {"check_method": "tcp", "ip": "10.0.0.1"}, {"name": ""}):
        with pytest.raises(forms.Invalid):
            forms.host({**HOST, "broadcast": "", **change})


def test_telegram_link(app, monkeypatch):
    def api(token, method, **params):
        if method == "getMe":
            return {"username": "my_bot"}
        if method == "getUpdates":
            code = q(app, "SELECT telegram_code FROM users WHERE username = 'ann'")[0]["telegram_code"]
            return [{"message": {"text": f"/start {code}", "chat": {"id": 7, "type": "private"}}}]
    monkeypatch.setattr(telegram, "call", api)
    token = "123456:" + "a" * 35
    Browser(app, "local-admin").post("/admin/settings", token=token)
    ann, bob = Browser(app, "ann"), Browser(app, "bob")
    for b in (ann, bob):
        b.post("/account/telegram", action="start")
        assert b"t.me/my_bot" in b.get("/account").data
        b.post("/account/telegram", action="finish")
    chats = {r["username"]: r["telegram_chat_id"] for r in q(app, "SELECT * FROM users")}
    assert chats["ann"] == "7" and chats["bob"] is None
    assert token not in Browser(app, "local-admin").get("/admin/settings").text


def test_many_hosts_are_woken_together(app, monkeypatch):
    sent = []
    monkeypatch.setattr(net, "send_magic", lambda mac, *_: sent.append(mac) or ["10.0.0.255"])
    monkeypatch.setattr(net, "is_online", lambda *_: False)
    with db.session(app.cfg.db_path) as c:
        for n in range(40):
            c.execute("INSERT INTO hosts (user_id, name, mac, ip, check_method) VALUES (1, ?, ?, '10.0.0.5', 'ping')",
                      (str(n), str(n)))
        for host in c.execute("SELECT * FROM hosts").fetchall():
            app.waker.start(c, host, "schedule")
    time.sleep(1)  # less than the 2 seconds for which each host is awaited
    assert len(sent) == 40
    finished(app)


def test_a_solved_name_problem_is_not_reported(app, monkeypatch):
    calls = []

    def check(*_):
        calls.append(1)
        error = "The name pc.lan is not known to the DNS server" if len(calls) == 1 else None
        return {"online": False, "error": error, "ip": None}
    monkeypatch.setattr(net, "check", check)
    monkeypatch.setattr(net, "is_online", lambda *_: False)
    monkeypatch.setattr(net, "send_magic", lambda *_: ["10.0.0.255"])
    b = Browser(app, "ann")
    b.post("/hosts/new", **{**HOST, "ip": "pc.lan", "check_method": "ping"})
    b.post("/hosts/1/wake")
    assert finished(app)[0]["detail"] == "No answer within 2 seconds"


def test_no_dns_warning_without_a_check(app, monkeypatch):
    def lookup(*_):
        raise socket.gaierror(-2, "Name or service not known")
    monkeypatch.setattr(socket, "getaddrinfo", lookup)
    b = Browser(app, "ann")
    assert "not known" not in b.post("/hosts/new", follow=True, **{**HOST, "ip": "pc.lan"}).text
    page = b.post("/hosts/1", follow=True, **{**HOST, "ip": "pc.lan", "check_method": "ping"}).text
    assert "not known" in page


def test_csv_for_spreadsheets():
    row = {**dict.fromkeys(forms.FIELDS, ""), "name": "Città", "mac": "00:11:22:aa:bb:cc", "port": 9,
           "check_method": "none"}
    raw = forms.export_csv([row]).encode()
    assert raw.startswith(b"\xef\xbb\xbf") and forms.import_csv(raw)[0]["name"] == "Città"
    full = "name;mac\n" + "".join(f"h{n};0011220{n:05x}\n" for n in range(forms.MAX_ROWS))
    assert len(forms.import_csv((full + ";\n").encode())) == forms.MAX_ROWS  # an empty last row is not a host
    with pytest.raises(forms.Invalid):
        forms.import_csv((full + "one more;001122ffffff\n").encode())


def test_compose_files_have_no_unsupported_limits():
    for path in Path(__file__).parents[1].glob("compose*.yaml"):
        assert not re.search(r"^\s*(mem_|cpus|cpu_)", path.read_text(), re.M), path.name
