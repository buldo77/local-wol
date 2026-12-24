"""Every text of the interface has a translation, with the same values, and is shown in the right language."""
import ast
import re
import time
from datetime import datetime
from pathlib import Path

import pyotp
import pytest

from test_app import HOST, PW, Browser, app, finished, q  # noqa: F401
from localwol import __version__, db, i18n, net, telegram
from localwol.config import Config
from localwol.i18n import Msg, Stamp, stored, tr

SOURCE = Path(i18n.__file__).parent
CALLS = {"_": 0, "rich": 0, "Msg": 0, "Invalid": 0, "UnknownName": 0, "TelegramError": 0, "BackupError": 0, "tell": 0, "say": 1, "abort": 1}
ERRORS = ("This page is for administrators only.",
          "This page or item does not exist, or it was deleted.",
          "This address only accepts the buttons of the application.",
          "The file is larger than 1 MB.",
          "Something went wrong. The details are in the container log.")


def texts():
    """All the English texts passed to the translation, in the templates and in the code."""
    found = {*ERRORS, *i18n.STORED}
    for path in SOURCE.glob("templates/*.html"):
        source = path.read_text()
        found.update(re.findall(r"\b(?:_|rich)\('([^']+)'", source))
        for labels in re.findall(r"\bfor [\w, ]*label[\w, ]* in (\[.*?\])\s*(?:\+ (\(.*?\) if))?.*?%\}", source, re.S):
            for part in labels:
                part = re.sub(r"\b_\(.*?\)", "", part)
                found.update(t for t in re.findall(r"'([A-Z][^']+)'", part))
    for path in SOURCE.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            name = getattr(getattr(node, "func", None), "id", getattr(getattr(node, "func", None), "attr", None))
            if isinstance(node, ast.Call) and name in CALLS and len(node.args) > CALLS[name]:
                text = node.args[CALLS[name]]
                for option in (text.body, text.orelse) if isinstance(text, ast.IfExp) else (text,):
                    if isinstance(option, ast.Constant) and isinstance(option.value, str):
                        found.add(option.value)
    return found


SAME = {"{label} {name}{origin}: {detail}"}


@pytest.mark.parametrize("lang", [c for c in i18n.LANGUAGES if c != "en"])
def test_catalogue_is_complete(lang):
    catalogue, used = i18n.CATALOGS[lang].TEXTS, texts() - SAME
    assert len(used) > 200
    assert not sorted(used - set(catalogue)), "texts without translation"
    assert not sorted(set(catalogue) - used), "translations no longer used"
    parts = lambda text: sorted(re.findall(r"\{\w+\}|</?\w+", text))
    for english, translated in catalogue.items():
        assert translated.strip() and set(parts(english)) == set(parts(translated)), english
    assert len(i18n.CATALOGS[lang].DATES) == 19  # 7 days and 12 months


def choose(b, **values):
    return b.post("/account/preferences", follow=True, **{"lang": "", "theme": "", **values}).text


def test_language_and_theme_are_personal(app):  # noqa: F811
    ann, bob = Browser(app, "ann"), Browser(app, "bob")
    assert '<html lang="en">' in ann.get("/").text
    page = choose(ann, lang="it", theme="dark")
    assert '<html lang="it" data-theme="dark">' in page and "Preferenze salvate." in page
    assert '<html lang="en">' in bob.get("/").text
    # The sign-in page of this browser keeps them; another browser does not.
    ann.post("/logout")
    assert '<html lang="it" data-theme="dark">' in ann.get("/login").text
    assert '<html lang="en">' in Browser(app).get("/login").text
    ann.login("ann")
    page = choose(ann)
    assert '<html lang="en">' in page
    assert '<html lang="en">' in choose(ann, lang="xx", theme='"><script>')


def test_every_page_in_both_languages(app):  # noqa: F811
    b = Browser(app, "local-admin")
    b.post("/hosts/new", **HOST)
    b.post("/schedules/new", hosts=1, kind="weekly", days="02", run_time="07:30")
    for lang in i18n.LANGUAGES:
        choose(b, lang=lang)
        for url in ("/", "/hosts/new", "/hosts/1", "/hosts/import", "/schedules", "/schedules/new", "/schedules/1",
                    "/history", "/account", "/account/password", "/account/2fa", "/admin/users", "/admin/settings",
                    "/nope"):
            page = b.get(url).text
            assert f'<html lang="{lang}">' in page and f"Local-WoL {__version__}" in page, url
    assert "Lun, Mer" in b.get("/schedules").text
    assert "Questa pagina o questo elemento non esiste" in page


def test_browser_language_and_choice_at_sign_in(app):  # noqa: F811
    italian = {"Accept-Language": "it-IT,it;q=0.9,en;q=0.8"}
    b = Browser(app)
    assert "Accedi" in b.c.get("/login", headers=italian).text
    assert f"Local-WoL {__version__}" in b.get("/login").text
    assert '<html lang="en">' in b.c.get("/login", headers={"Accept-Language": "fr"}).text
    b.get("/login?lang=it")
    assert "Nome utente o password errati." in b.login("ann", "wrong").text
    b.login("ann")
    assert q(app, "SELECT lang FROM users WHERE username = 'ann'")[0]["lang"] == "it"
    # The choice made on the sign-in page also survives the step of the authenticator.
    secret = pyotp.random_base32()
    with db.session(app.cfg.db_path) as c:
        c.execute("UPDATE users SET totp_secret = ? WHERE username = 'bob'", (secret,))
    b = Browser(app)
    b.get("/login?lang=it")
    b.login("bob")
    assert "Inserisci il codice" in b.get("/login/code").text
    b.post("/login/code", code=pyotp.TOTP(secret).now())
    assert '<html lang="it">' in b.get("/").text


def test_values_are_escaped(app):  # noqa: F811
    b = Browser(app, "ann")
    choose(b, lang="it")
    page = b.post("/hosts/new", follow=True, **{**HOST, "name": "<b>{x}</b>"}).text
    assert "&lt;b&gt;{x}&lt;/b&gt; salvato." in page and "<b>{x}" not in page
    assert b.get("/api/state").status_code == 200


def test_errors_in_italian(app):  # noqa: F811
    b = Browser(app, "ann")
    choose(b, lang="it")
    page = b.post("/hosts/new", **{**HOST, "port": "0"}).text
    assert "Porta WoL: inserisci un numero da 1 a 65535." in page
    assert "12 cifre esadecimali" in b.post("/hosts/new", **{**HOST, "mac": "zz"}).text
    import io
    page = b.post("/hosts/import", file=(io.BytesIO(b"name,mac\nA,zz\nB,yy\n"), "h.csv")).text
    assert "riga 2: " in page and "; riga 3: " in page and "Non è stato importato nulla" in page


def test_wake_results_follow_the_language(app, monkeypatch):  # noqa: F811
    messages, answers = [], iter([False, True])
    monkeypatch.setattr(telegram, "notify", lambda token, chat, text: messages.append(text))
    monkeypatch.setattr(net, "send_magic", lambda *a: ["10.0.0.255"])
    monkeypatch.setattr(net, "is_online", lambda *a: next(answers))
    b = Browser(app)
    b.c.environ_base["HTTP_ACCEPT_LANGUAGE"] = "it"
    b.login("ann")
    b.get("/")  # automatic: the language of the browser is remembered for Telegram
    b.post("/hosts/new", **{**HOST, "ip": "10.0.0.5", "check_method": "ping"})
    b.post("/hosts/1/wake")
    assert finished(app)[0]["detail"] == "On after 0 seconds"  # stored in English
    time.sleep(0.2)
    assert messages == ["⏳ PC: pacchetto di accensione inviato", "✅ OK PC: Acceso dopo 0 secondi"]
    assert "Acceso dopo 0 secondi" in b.get("/history").text
    choose(b, lang="en")
    assert "On after 0 seconds" in b.get("/history").text


def test_stored_results():
    stamp = datetime(2030, 3, 5, 7, 30).strftime("%a %d %b %H:%M")
    problem = Msg("The name {name} is not known to the DNS server", name="pc.lan")
    for message, italian in (
            (Msg("No answer within {seconds} seconds. {problem}", seconds=180, problem=problem),
             "Nessuna risposta entro 180 secondi. Il nome pc.lan non è noto al server DNS"),
            (Msg("No answer within {seconds} seconds", seconds=180), "Nessuna risposta entro 180 secondi"),
            (Msg("Missed the wake of {when}: the application was not running", when=Stamp(stamp)),
             "Saltata l'accensione di Mar 05 mar 07:30: l'applicazione non era in funzione")):
        assert tr("it", message) == tr("it", stored(str(message))) == italian
        assert tr("en", stored(str(message))) == str(message)
    assert tr("it", stored("Something else")) == "Something else"


def test_data_from_the_previous_version(tmp_path):
    """Version 1.4.0 had no language and theme columns."""
    cfg = Config(data_dir=str(tmp_path), background=False)
    db.init(cfg)
    with db.session(cfg.db_path) as c:
        for column in db.USER_COLUMNS:
            c.execute(f"ALTER TABLE users DROP COLUMN {column}")
        db.create_user(c, "old", PW)
    db.init(cfg)
    db.init(cfg)
    with db.session(cfg.db_path) as c:
        assert [tuple(r) for r in c.execute("SELECT lang, theme FROM users WHERE username = 'old'")] == [("", "")]
