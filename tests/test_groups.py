import time
from datetime import datetime

import pytest

from test_app import HOST, PW, Browser, app, finished, q  # noqa: F401
from localwol import db, forms, net, telegram


@pytest.fixture
def three(app, monkeypatch):  # noqa: F811
    """Ann with hosts 1, 2 and 3, packets that go nowhere and a list of the messages."""
    app.sent, app.messages = [], []
    monkeypatch.setattr(net, "send_magic", lambda mac, *_: app.sent.append(mac[-1]) or ["10.0.0.255"])
    monkeypatch.setattr(telegram, "notify", lambda token, chat, text: app.messages.append(text))
    b = app.ann = Browser(app, "ann")
    for n in (1, 2, 3):
        b.post("/hosts/new", **{**HOST, "name": f"H{n}", "mac": f"00112233445{n}"})
    return app


def test_group(three):
    b = three.ann
    assert b.post("/groups/new", name="", hosts=[1]).status_code == 422
    assert b.post("/groups/new", name="Lab").status_code == 422
    assert b.post("/groups/new", name="Lab", hosts=[1, 2]).status_code == 302
    assert b.post("/groups/new", name="LAB", hosts=[3]).status_code == 422
    assert "Lab" in b.get("/").text and b.get("/groups/1").status_code == 200
    b.post("/groups/1/wake")
    finished(three)
    time.sleep(0.2)
    assert sorted(three.sent) == ["1", "2"]
    assert len(three.messages) == 3 and "⏳ Waking 2 hosts: H1, H2" in three.messages
    b.post("/groups/1", name="Lab 2", hosts=[3])
    assert [r["host_id"] for r in q(three, "SELECT host_id FROM group_members")] == [3]


def test_groups_are_private(three):
    three.ann.post("/groups/new", name="Lab", hosts=[1])
    bob = Browser(three, "bob")
    bob.post("/hosts/new", **HOST)
    assert "Lab" not in bob.get("/").text
    for url in ("/groups/1", "/groups/1/wake", "/groups/1/delete"):
        assert bob.post(url, name="x", hosts=[4]).status_code == 404
    assert bob.post("/groups/new", name="x", hosts=[1]).status_code == 404
    for wrong in ({"hosts": [4, 1]}, {"groups": [1]}):
        assert bob.post("/schedules/new", kind="weekly", days="0", run_time="07:30", **wrong).status_code == 404
    assert bob.post("/groups/new", name="Lab", hosts=[4]).status_code == 302  # the same name, another user


def test_schedule_with_hosts_and_groups(three):
    b = three.ann
    b.post("/groups/new", name="Lab", hosts=[1, 2])
    data = dict(kind="weekly", days="0", run_time="07:30")
    assert b.post("/schedules/new", **data).status_code == 422
    b.post("/schedules/new", hosts=[2, 3], groups=[1], **data)
    assert "group Lab, H2, H3" in b.get("/schedules").text
    assert b.get("/schedules/1").text.count("checked") == 5  # 3 targets, the repetition and Monday
    b.post("/groups/1", name="Lab", hosts=[1])  # the group is read when the schedule runs
    three.scheduler.tick(datetime(2030, 1, 7, 7, 30, 5, tzinfo=three.cfg.tz))
    finished(three)
    assert sorted(three.sent) == ["1", "2", "3"]
    three.scheduler.tick(datetime(2030, 1, 14, 9, 0, tzinfo=three.cfg.tz))  # missed
    time.sleep(0.3)
    assert len([m for m in three.messages if "Missed" in m and "H1, H2, H3" in m]) == 1
    assert len(q(three, "SELECT 1 FROM wake_log WHERE detail LIKE 'Missed%'")) == 3
    # The schedule lives as long as something is left to wake.
    b.post("/hosts/2/delete")
    b.post("/hosts/3/delete")
    assert len(q(three, "SELECT 1 FROM schedules")) == 1
    b.post("/groups/1/delete")
    assert q(three, "SELECT 1 FROM schedules") == [] and len(q(three, "SELECT 1 FROM hosts")) == 1


def test_longest_wait_of_a_host(three, monkeypatch):
    monkeypatch.setattr(net, "is_online", lambda *_: False)
    b, data = three.ann, {**HOST, "mac": "001122334451", "ip": "10.0.0.5", "check_method": "ping"}
    for wrong in ("5", "901", "x"):
        assert b.post("/hosts/1", **data, wake_timeout=wrong).status_code == 422
    assert b.post("/hosts/1", **data, wake_timeout="600").status_code == 302
    assert "wake_timeout" in b.get("/hosts.csv").text and ",600" in b.get("/hosts.csv").text
    with db.session(three.cfg.db_path) as c:
        c.execute("UPDATE hosts SET wake_timeout = 1 WHERE id = 1")
    b.post("/hosts/1/wake")
    assert finished(three)[0]["detail"] == "No answer within 1 seconds"


@pytest.mark.parametrize("choice, expected", [("", 4), ("errors", 1), ("schedules", 2)])
def test_messages_to_receive(three, monkeypatch, choice, expected):
    b = three.ann
    with db.session(three.cfg.db_path) as c:
        db.set_setting(c, "telegram_token", "T")
    b.post("/account/telegram", action="choose", notify=choice)
    monkeypatch.setattr(net, "is_online", lambda *_: False)
    with db.session(three.cfg.db_path) as c:
        c.execute("UPDATE hosts SET check_method = 'ping', ip = '10.0.0.5', wake_timeout = 1 WHERE id = 1")
        b.post("/hosts/1/wake")  # start and KO
        host = c.execute("SELECT * FROM hosts WHERE id = 2").fetchone()
        three.waker.start(c, host, "schedule")  # Sent
        three.waker.notify(host["user_id"], "⏳", "start", "schedule")
    finished(three)
    time.sleep(0.3)
    assert len(three.messages) == expected


def test_delivery_problems(app, monkeypatch):  # noqa: F811
    problem = []

    def call(token, method, **params):
        if problem:
            raise problem[0]
    monkeypatch.setattr(telegram, "call", call)
    with db.session(app.cfg.db_path) as c:
        db.set_setting(c, "telegram_token", "T")
        db.set_setting(c, "telegram_bot", "bot")
        c.execute("UPDATE users SET telegram_chat_id = '42'")
        users = {r["username"]: r["id"] for r in c.execute("SELECT * FROM users")}
    ann, bob, admin = (Browser(app, n) for n in ("ann", "bob", "local-admin"))
    blocked = telegram.TelegramError("Telegram answered: {reason}", reason="Forbidden: bot was blocked by the user")
    blocked.status = 403
    problem[:] = [blocked]
    app.waker.notify(users["ann"], "x")
    # Only she sees it: it says nothing about the bot.
    assert "blocked by the user" in ann.get("/account").text
    for page in (bob.get("/account"), admin.get("/admin/settings"), admin.get("/account")):
        assert "not delivered" not in page.text and "not being delivered" not in page.text
    refused = telegram.TelegramError("Telegram answered: {reason}", reason="Unauthorized")
    refused.status = 401
    problem[:] = [refused]
    app.waker.notify(users["ann"], "x")
    page = admin.get("/admin/settings").text
    assert "not being delivered" in page and "Unauthorized" in page and ">ann<" not in page
    problem.clear()
    ann.post("/account/telegram", action="test")
    assert "Last message delivered" in ann.get("/account").text
    assert "not being delivered" not in admin.get("/admin/settings").text


def test_too_many_messages_are_sent_later(monkeypatch):
    calls, busy = [], telegram.TelegramError("Telegram answered: {reason}", reason="Too Many Requests")
    busy.status, busy.retry_after = 429, 1
    waits = []

    def call(*_, **__):
        calls.append(1)
        if len(calls) == 1:
            raise busy
    monkeypatch.setattr(telegram, "call", call)
    monkeypatch.setattr(telegram.time, "sleep", waits.append)
    assert telegram.notify("T", "1", "x") and len(calls) == 2 and waits == [1]


def test_separator(app):  # noqa: F811
    import io
    b = Browser(app, "ann")
    b.post("/hosts/new", **{**HOST, "notes": "a#b;c,d"})
    first = lambda: b.get("/hosts.csv").text.splitlines()[0].lstrip("\ufeff")
    prefer = lambda **values: b.post("/account/preferences", follow=True, **values).text
    assert first().startswith("name,mac")
    prefer(lang="it")
    assert first().startswith("name;mac")
    prefer(lang="it", csv_separator="tab")
    assert first().startswith("name\tmac")
    for bad in ("", "ab", "a", "_", '"', "1", " "):
        assert "separatore deve" in prefer(lang="it", csv_separator="custom", csv_custom=bad)
    assert first().startswith("name\tmac")
    prefer(csv_separator="custom", csv_custom="#")
    data = b.get("/hosts.csv").data
    assert first().startswith("name#mac") and "a#b;c,d" in data.decode()
    b.post("/hosts/import", file=(io.BytesIO(data), "h.csv"))
    b.post("/hosts/import", file=(io.BytesIO(b"name;mac\nX;001122334455\n"), "h.csv"))
    assert [(h["name"], h["notes"]) for h in q(app, "SELECT * FROM hosts ORDER BY id")] == [("PC", "a#b;c,d"), ("X", "")]
    assert forms.import_csv(b"name|mac\nX|001122334455\n")[0]["name"] == "X"
