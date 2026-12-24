"""Interface languages.

The English text is the key: `Msg` keeps a text together with its values, so that the same message can be
stored in English and shown to each user in their own language. To add a language, copy it.py, translate the
values and add the module to CATALOGS and the name to LANGUAGES.
"""
import re

from . import it

LANGUAGES = {"en": "English", "it": "Italiano"}
CATALOGS = {"it": it}
DATE_WORDS = re.compile(r"\b(Mon|Tue|Wed|Thu|Fri|Sat|Sun|Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\b")


def pick(*choices):
    """The first supported language among the choices, or English."""
    return next((c for c in choices if c in LANGUAGES), "en")


class Stamp(str):
    """A date written in English, whose day and month names are translated when it is shown."""


class Msg(str):
    """A text with named values. As a plain string it is the English text."""

    def __new__(cls, template, **values):
        if isinstance(template, Msg):
            return template
        self = super().__new__(cls, _fill("en", template, values))
        self.template, self.values = template, values
        return self


class Explained(Exception):
    """An error whose text is shown to the user."""

    def __init__(self, template, **values):
        super().__init__(Msg(template, **values))

    @property
    def text(self):
        return self.args[0]


def date_text(lang, text):
    words = CATALOGS[lang].DATES if lang in CATALOGS else {}
    return DATE_WORDS.sub(lambda m: words.get(m[0], m[0]), text)


def _fill(lang, template, values):
    return template.format(**{k: tr(lang, v) for k, v in values.items()}) if values else template


def tr(lang, value):
    """Translate a Msg, a Stamp or a list of them. Anything else, such as a host name, is left as it is."""
    if isinstance(value, Msg):
        return _fill(lang, lookup(lang, value.template), value.values)
    if isinstance(value, Stamp):
        return date_text(lang, value)
    if isinstance(value, list):
        return "; ".join(tr(lang, v) for v in value)
    return value


def lookup(lang, template):
    return CATALOGS[lang].TEXTS.get(template, template) if lang in CATALOGS else template


# Results are stored in the history in English: these are the texts to recognise when showing them.
STORED = [
    "Already on",
    "On after {seconds} seconds",
    "Packet sent to {targets}. Result not verified: no online check set",
    "No answer within {seconds} seconds. {problem}",
    "No answer within {seconds} seconds",
    "Packet not sent. {error}",
    "Unexpected error, see the container log",
    "Interrupted: the application restarted",
    "Missed the wake of {when}: the application was not running",
    "Missed {count} wakes, from {first} to {last}: the application was not running",
    "The name {name} is not known to the DNS server",
    "The name {name} points to {ip}, which is not a machine on your network",
    # Not in the history, but stored in the same way: messages not delivered and backups.
    "Telegram answered: {reason}",
    "Telegram cannot be reached from the NAS",
    "The folder {folder} cannot be used: {error}. Check that it is mounted in the container and that Local-WoL can "
    "write to it",
    "The network share refused the username or the password",
    "The network share cannot be used: {error}",
    "The S3 storage cannot be used: {error}",
]
_PATTERNS = [(t, re.compile(re.sub(r"\\{(\w+)\\}", r"(?P<\1>.+?)", re.escape(t)), re.S)) for t in STORED]


def stored(text):
    """Turn a text read from the history back into a Msg, or return it unchanged if it is not known."""
    for template, pattern in _PATTERNS:
        found = pattern.fullmatch(text)
        if found:
            values = found.groupdict()
            for key in values:
                if key in ("when", "first", "last"):
                    values[key] = Stamp(values[key])
                elif key == "problem":
                    values[key] = stored(values[key])
            return Msg(template, **values)
    return text
