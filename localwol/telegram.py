import http.client
import json
import logging
import urllib.error
import urllib.request

from .i18n import Explained

log = logging.getLogger("localwol.telegram")
API = "https://api.telegram.org"


class TelegramError(Explained):
    pass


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
            reason = json.load(exc).get("description", "")
        except ValueError:
            reason = ""
        raise TelegramError("Telegram answered: {reason}", reason=reason or exc.code) from None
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
    if not token or not chat_id:
        return
    try:
        call(token, "sendMessage", chat_id=chat_id, text=text)
    except TelegramError as exc:
        log.warning("Notification not delivered: %s", exc)
