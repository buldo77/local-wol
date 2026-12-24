import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

import pytest

from test_app import HOST, PW, Browser, app, q  # noqa: F401
from localwol import backup, cli, db, s3, telegram
from localwol.config import Config
from localwol.web import create_app

FORM = {"enabled": "1", "day": "", "time": "03:00", "keep": "2", "local": "1", "current": PW}


def result(app):  # noqa: F811
    with db.session(app.cfg.db_path) as c:
        return backup.last(c)


def test_only_administrators_and_only_with_the_password(app):  # noqa: F811
    ann, admin = Browser(app, "ann"), Browser(app, "local-admin")
    assert ann.get("/admin/backup").status_code == 403
    assert ann.post("/admin/backup", action="now").status_code == 403
    assert admin.post("/admin/backup", **{**FORM, "current": "wrong"}).status_code == 422
    assert q(app, "SELECT * FROM settings WHERE key = 'backup'") == []
    assert admin.post("/admin/backup", **FORM).status_code == 302


def test_secrets_are_kept_and_never_shown(app):  # noqa: F811
    b = Browser(app, "local-admin")
    full = {**FORM, "smb": "1", "smb_server": "nas2", "smb_share": "Backup", "smb_username": "u",
            "smb_password": "smb-secret", "password": "a long password", "s3": "1", "s3_endpoint": "https://s3.lan/",
            "s3_bucket": "bucket", "s3_access_key": "AK", "s3_secret_key": "s3-secret"}
    assert b.post("/admin/backup", **full).status_code == 302
    empty = {**full, "smb_password": "", "password": "", "s3_secret_key": ""}
    assert b.post("/admin/backup", **empty).status_code == 302
    with db.session(app.cfg.db_path) as c:
        conf = backup.settings(c, app.cfg)
    assert (conf["smb_password"], conf["password"], conf["s3_secret_key"]) == (
        "smb-secret", "a long password", "s3-secret")
    page = b.get("/admin/backup").text + b.post("/admin/backup", **{**full, "keep": "0"}).text
    assert not any(secret in page for secret in ("smb-secret", "a long password", "s3-secret"))
    assert b.post("/admin/backup", **{**empty, "no_password": "1"}).status_code == 302
    with db.session(app.cfg.db_path) as c:
        assert backup.settings(c, app.cfg)["password"] == ""


@pytest.mark.parametrize("change", [
    {"local": ""}, {"folder": "/etc"}, {"folder": "/backup/../etc"}, {"folder": "/backups2"}, {"keep": "x"},
    {"time": "25:00"}, {"day": "9"}, {"password": "short"}, {"smb": "1"},
    {"smb": "1", "smb_server": "a\\b", "smb_share": "x", "smb_username": "u", "smb_password": "p"},
    {"s3": "1", "s3_endpoint": "ftp://x"}, {"s3": "1", "s3_endpoint": "https://user@host/path"},
    {"s3_folder": "../x"}])
def test_wrong_settings_are_refused(app, change):  # noqa: F811
    assert Browser(app, "local-admin").post("/admin/backup", **{**FORM, **change}).status_code == 422


@pytest.mark.parametrize("password", ["", "a long password"])
def test_backup_and_restore(app, monkeypatch, capsys, password):  # noqa: F811
    monkeypatch.setenv("DATA_DIR", app.cfg.data_dir)
    monkeypatch.setattr(cli, "run_as_data_owner", lambda *_: None)
    folder = backup.default_folder(app.cfg)
    b = Browser(app, "local-admin")
    b.post("/hosts/new", **HOST)
    assert b.post("/admin/backup", **{**FORM, "password": password}).status_code == 302
    os.makedirs(folder)
    for name in ("local-wol-20200101-000000.zip", "local-wol-20200102-000000.zip.enc", "mine.zip"):
        open(os.path.join(folder, name), "w").close()
    app.backups.run()
    name = result(app)["name"]
    assert result(app)["results"] == [["local", ""]]
    assert sorted(os.listdir(folder)) == ["local-wol-20200102-000000.zip.enc", name, "mine.zip"]
    assert name.endswith(".enc") == bool(password)
    assert "OK" in b.get("/admin/backup").text
    b.post("/hosts/1/delete")
    if password:
        assert cli.main(["restore", name]) == 1
        monkeypatch.setenv("BACKUP_PASSWORD", "another password")
        assert cli.main(["restore", name]) == 1 and "Wrong password" in capsys.readouterr().out
        monkeypatch.setenv("BACKUP_PASSWORD", password)
    assert cli.main(["restore", name]) == 0 and "3 users, 1 hosts" in capsys.readouterr().out
    assert q(app, "SELECT * FROM hosts") == []  # nothing changes until the restart
    again = create_app(app.cfg)
    again.cfg = app.cfg
    assert q(again, "SELECT name FROM hosts") == [{"name": "PC"}]
    assert [n for n in os.listdir(app.cfg.data_dir) if n.startswith("before-restore")]
    assert not os.path.exists(os.path.join(app.cfg.data_dir, "restore"))
    assert b.get("/").status_code == 200


def test_wrong_files_are_not_restored(app, tmp_path):  # noqa: F811
    import zipfile
    (tmp_path / "x").write_bytes(b"no")
    with zipfile.ZipFile(tmp_path / "y", "w") as z:
        z.writestr("../evil", "x")
        z.writestr("localwol.db", "not a database")
    for name in ("x", "y"):
        with pytest.raises(backup.BackupError):
            backup.prepare_restore(app.cfg, tmp_path / name)
    assert not (tmp_path / "restore").exists() and not (tmp_path.parent / "evil").exists()


def test_time_of_the_backup(app, monkeypatch):  # noqa: F811
    done, tz = [], app.cfg.tz
    monkeypatch.setattr(app.backups, "run", lambda: done.append(1))
    tick = lambda *when: app.backups.tick(datetime(*when, tzinfo=tz).astimezone(timezone.utc))
    tick(2030, 1, 7, 12, 0); assert not done  # first start: from tomorrow
    tick(2030, 1, 8, 2, 59); assert not done
    tick(2030, 1, 8, 3, 0); tick(2030, 1, 8, 3, 1); assert len(done) == 1
    tick(2030, 1, 11, 9, 0); tick(2030, 1, 11, 9, 1); assert len(done) == 2  # stopped for days: once, at once
    with db.session(app.cfg.db_path) as c:
        db.set_setting(c, "backup", '{"day": "0", "time": "05:00"}')
    tick(2030, 1, 13, 23, 0); assert len(done) == 2
    tick(2030, 1, 14, 5, 0); assert len(done) == 3
    with db.session(app.cfg.db_path) as c:
        db.set_setting(c, "backup", '{"enabled": false}')
    tick(2030, 3, 1, 5, 0); assert len(done) == 3


def test_a_failure_is_shown_and_told_to_administrators(app, monkeypatch):  # noqa: F811
    messages = []
    monkeypatch.setattr(telegram, "notify", lambda token, chat, text: messages.append((chat, text)))
    with db.session(app.cfg.db_path) as c:
        c.execute("UPDATE users SET telegram_chat_id = username, notify = 'schedules', lang = 'it'")
        db.set_setting(c, "backup", '{"local": true, "folder": "/proc/nothing", "s3": true, "s3_bucket": "b", '
                                    '"s3_endpoint": "http://127.0.0.1:1", "s3_access_key": "a", "s3_secret_key": "s"}')
    app.backups.run()
    assert all(error for _, error in result(app)["results"]) and len(result(app)["results"]) == 2
    assert messages == [("local-admin", "❌ Il backup di Local-WoL non è riuscito. Vedi la pagina Backup.")]
    page = Browser(app, "local-admin").get("/admin/backup").text
    assert "La cartella /proc/nothing non è utilizzabile" in page and "Lo storage S3 non è utilizzabile" in page


def test_s3_requests():
    """The signature is the one of the example in the AWS documentation (GET, list objects)."""
    conf = {"endpoint": "https://examplebucket.s3.amazonaws.com", "region": "us-east-1",
            "access_key": "AKIAIOSFODNN7EXAMPLE", "secret_key": "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"}
    headers = s3.signed_headers(conf, "GET", "/", {"max-keys": "2", "prefix": "J"}, b"",
                                datetime(2013, 5, 24, tzinfo=timezone.utc))
    assert headers["Authorization"].endswith("34b48302e7b5fa45bde8084f4b7868a86f0a534bc59db6670ed5711ef69dc6f7")


def test_s3_pages_and_errors():
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append(self.path)
            ns = 'xmlns="http://s3.amazonaws.com/doc/2006-03-01/"'
            if "missing" in self.path:
                code, body = 404, "<Error><Code>NoSuchBucket</Code><Message>No bucket</Message></Error>"
            elif "continuation" in self.path:
                code, body = 200, f"<R {ns}><Contents><Key>a/two</Key></Contents></R>"
            else:
                code, body = 200, (f"<R {ns}><Contents><Key>a/one</Key></Contents>"
                                   "<NextContinuationToken>x=/</NextContinuationToken></R>")
            self.send_response(code)
            self.end_headers()
            self.wfile.write(body.encode())

        def log_message(self, *_):
            pass
    server = HTTPServer(("127.0.0.1", 0), Handler)
    Thread(target=server.serve_forever, daemon=True).start()
    conf = {"endpoint": f"http://127.0.0.1:{server.server_port}", "region": "r", "bucket": "b", "access_key": "a",
            "secret_key": "s"}
    assert s3.names(conf, "a/") == ["one", "two"] and "continuation-token=x%3D%2F" in seen[1]
    with pytest.raises(s3.S3Error, match="NoSuchBucket: No bucket"):
        s3.names({**conf, "bucket": "missing"}, "")
    server.shutdown()


def test_data_from_version_1_5(tmp_path):
    """A schedule had one host; it keeps it, and the previous database stays aside."""
    path = tmp_path / "localwol.db"
    old = sqlite3.connect(path)
    old.executescript((Path(__file__).parent / "schema_1_5.sql").read_text())
    old.executescript("""
        INSERT INTO users (id, username, password_hash, created_at) VALUES (1, 'ann', 'x', 0);
        INSERT INTO hosts (id, user_id, name, mac) VALUES (5, 1, 'PC', 'm1'), (6, 1, 'NAS', 'm2');
        INSERT INTO schedules (id, user_id, host_id, kind, days, run_time, enabled, last_run) VALUES
          (3, 1, 5, 'weekly', '01', '07:30', 1, '2026-01-01'), (9, 1, 6, 'weekly', '2', '08:00', 0, '');
    """)
    old.close()
    cfg = Config(data_dir=str(tmp_path), background=False)
    db.init(cfg)
    db.init(cfg)
    with db.session(cfg.db_path) as c:
        assert [tuple(r) for r in c.execute("SELECT id, days, run_time, enabled, last_run FROM schedules")] == [
            (3, "01", "07:30", 1, "2026-01-01"), (9, "2", "08:00", 0, "")]
        assert [tuple(r) for r in c.execute("SELECT * FROM schedule_targets")] == [(3, 5, None), (9, 6, None)]
        assert c.execute("PRAGMA foreign_key_check").fetchall() == []
        new = c.execute("INSERT INTO schedules (user_id, kind, run_time) VALUES (1, 'weekly', '09:00')").lastrowid
        assert new == 10  # ids are not reused
        c.execute("DELETE FROM users")
        for table in ("hosts", "schedules", "schedule_targets"):
            assert not c.execute(f"SELECT 1 FROM {table}").fetchone(), table
    assert (tmp_path / "localwol.db.before-1.6.0").exists()
