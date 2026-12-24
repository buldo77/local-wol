import http.client
import json
import logging
import time
import urllib.error
import urllib.request

from . import db
from .i18n import Explained

log = logging.getLogger("localwol.telegram")
API = "https://api.telegram.org"


class TelegramError(Explained):
    status = 0  # HTTP status, or 0 if there was no answer
    retry_after = 0

    @property
    def general(self):
        """The problem is of the bot or of the network, not of one chat."""
        return self.status in (0, 401, 404)


def call(token, method, **params):
    request = urllib.request.Request(
        f"{API}/bot{token}/{method}",
        data=json.dumps(params).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return json.load(response)["result"]
    except urllib.error.HTTPError as exc:
        try:
            answer = json.load(exc)
        except (OSError, ValueError):
            answer = {}
        error = TelegramError("Telegram answered: {reason}", reason=answer.get("description") or exc.code)
        error.status = exc.code
        error.retry_after = (answer.get("parameters") or {}).get("retry_after", 0)
        raise error from None
    except (OSError, http.client.HTTPException, ValueError, KeyError):
        # Never include the exception: its text could contain the bot token.
        raise TelegramError("Telegram cannot be reached from the NAS") from None


def find_chat(token, code):
    """Return the chat that sent '/start <code>' to the bot, or None."""
    for update in reversed(call(token, "getUpdates", offset=-100, timeout=0)):
        message = update.get("message") or {}
        if message.get("text", "").split() == ["/start", code] and message["chat"]["type"] == "private":
            return str(message["chat"]["id"])
    return None


def notify(token, chat_id, text):
    """True if the message was delivered, None if the user has no chat."""
    if not token or not chat_id:
        return None
    try:
        call(token, "sendMessage", chat_id=chat_id, text=text)
    except TelegramError as exc:
        if not 0 < exc.retry_after <= 60:
            raise
        time.sleep(exc.retry_after)  # too many messages together, for example after waking a group
        call(token, "sendMessage", chat_id=chat_id, text=text)
    return True


def record(conn, user_id, error=None):
    """Remember how the last message went: for the user, and for administrators if it concerns everyone."""
    now = int(time.time())
    if error:
        log.warning("Notification not delivered: %s", error)
        conn.execute("UPDATE users SET telegram_error = ?, telegram_error_at = ? WHERE id = ?",
                     (str(error), now, user_id))
        if error.general:
            db.set_setting(conn, "telegram_problem", f"{now} {error}")
    else:
        conn.execute("UPDATE users SET telegram_error = '', telegram_ok_at = ? WHERE id = ?", (now, user_id))
        if db.get_setting(conn, "telegram_problem"):
            db.set_setting(conn, "telegram_problem", "")
