"""Validation of user input, shared by the forms and the CSV import."""
import csv
import io
import ipaddress
import re
from datetime import datetime

from .i18n import Explained, Msg
from .net import normalize_mac
from .wake import slot

FIELDS = ["name", "mac", "ip", "broadcast", "port", "check_method", "check_port", "notes", "wake_timeout"]
MAX_ROWS = 1000
WAIT = (10, 900)  # seconds; a wake keeps a thread busy while it waits
SEPARATORS = {"comma": ",", "semicolon": ";", "tab": "\t", "pipe": "|"}


class Invalid(Explained):
    pass


def _port(text, label):
    if not re.fullmatch(r"[0-9]{1,5}", text) or not 1 <= int(text) <= 65535:
        raise Invalid("{label} must be a number from 1 to 65535", label=label)
    return int(text)


def _ipv4(text, label):
    try:
        return ipaddress.IPv4Address(text)
    except ValueError:
        raise Invalid("{label} must be an IPv4 address, for example 192.168.1.20", label=label) from None


HOSTNAME = re.compile(r"(?=.{1,253}$)([a-z0-9_]([a-z0-9_-]{0,61}[a-z0-9_])?)(\.[a-z0-9_]([a-z0-9_-]{0,61}[a-z0-9_])?)*")


def _address(text):
    """An IPv4 address or a host name. Text made of digits and dots is taken as a mistyped address."""
    if re.fullmatch(r"[0-9.]+", text):
        address = _ipv4(text, Msg("IP address"))
        if address.is_loopback or address.is_multicast or address.is_unspecified or address.is_reserved:
            raise Invalid("IP address must belong to a machine on your network")
        return str(address)
    name = text.lower().rstrip(".")
    if not HOSTNAME.fullmatch(name):
        raise Invalid("Address must be an IPv4 address, for example 192.168.1.20, or a host name, "
                      "for example pc-office.home.lan")
    if name == "localhost" or name.endswith(".localhost"):
        raise Invalid("Address must belong to a machine on your network")
    return name


def separator(choice, custom):
    """The character to store for the choice of the user, or an empty text for automatic."""
    if choice != "custom":
        return SEPARATORS.get(choice, "")
    # Letters, digits and the characters of the column names and of quoting would make the file unreadable.
    if len(custom) != 1 or custom.isalnum() or custom in "_\"' " or not custom.isprintable():
        raise Invalid("The separator must be a single character, not a letter, a digit, a space, a quote or _")
    return custom


def host(data):
    get = lambda key: " ".join(str(data.get(key) or "").split())
    name, ip, broadcast = get("name"), get("ip"), get("broadcast")
    if not 1 <= len(name) <= 60:
        raise Invalid("Name must have 1 to 60 characters")
    try:
        mac = normalize_mac(get("mac"))
    except ValueError as exc:
        raise Invalid(exc.args[0]) from None
    if ip:
        ip = _address(ip)
    if broadcast:
        address = _ipv4(broadcast, Msg("Broadcast address"))
        if address.is_loopback or address.is_multicast or address.is_unspecified:
            raise Invalid("Broadcast address is not usable, for example enter 192.168.1.255")
    method = get("check_method").lower() or "none"
    if method not in ("none", "ping", "tcp"):
        raise Invalid("Online check must be none, ping or tcp")
    if method != "none" and not ip:
        raise Invalid("The online check needs the IP address or the host name")
    if method == "tcp" and not get("check_port"):
        raise Invalid("Enter the TCP port to check, for example 3389 or 22")
    notes = get("notes")
    if len(notes) > 200:
        raise Invalid("Notes can have up to 200 characters")
    wait = get("wake_timeout")
    if wait and (not re.fullmatch(r"[0-9]{1,4}", wait) or not WAIT[0] <= int(wait) <= WAIT[1]):
        raise Invalid("The longest wait must be from {low} to {high} seconds, or empty", low=WAIT[0], high=WAIT[1])
    return {
        "name": name, "mac": mac, "ip": ip, "broadcast": broadcast,
        "port": _port(get("port") or "9", Msg("WoL port")),
        "check_method": method,
        "check_port": _port(get("check_port"), Msg("TCP port")) if method == "tcp" else None,
        "notes": notes, "wake_timeout": int(wait) if wait else None,
    }


def schedule(data, days, tz):
    kind = data.get("kind")
    try:
        run_time = datetime.strptime(data.get("run_time", ""), "%H:%M").strftime("%H:%M")
    except ValueError:
        raise Invalid("Enter a time, for example 07:30") from None
    now = datetime.now(tz)
    if kind == "once":
        try:
            run_date = datetime.strptime(data.get("run_date", ""), "%Y-%m-%d").date().isoformat()
        except ValueError:
            raise Invalid("Enter the date") from None
        if slot(run_date, run_time, tz) <= now:
            raise Invalid("Date and time must be in the future")
        return {"kind": "once", "days": "", "run_date": run_date, "run_time": run_time, "last_run": ""}
    if kind != "weekly":
        raise Invalid("Choose when to repeat")
    chosen = "".join(d for d in "0123456" if d in days)
    if not chosen:
        raise Invalid("Choose at least one day")
    return {"kind": "weekly", "days": chosen, "run_date": "", "run_time": run_time,
            "last_run": last_run_for(run_time, tz)}


def last_run_for(run_time, tz):
    """A time already past today must wait for the next chosen day."""
    now = datetime.now(tz)
    today = now.date().isoformat()
    return today if slot(today, run_time, tz) <= now else ""


def export_csv(rows, delimiter=","):
    out = io.StringIO()
    out.write("\ufeff")  # without this mark Excel shows accented letters wrong
    writer = csv.writer(out, delimiter=delimiter)
    writer.writerow(FIELDS)
    for row in rows:
        cells = ["" if row[f] is None else str(row[f]) for f in FIELDS]
        # Keep spreadsheets from running a cell as a formula.
        writer.writerow(["'" + c if c[:1] in tuple("=+-@") and c else c for c in cells])
    return out.getvalue()


def _with_current(values, columns, existing):
    try:
        current = existing.get(normalize_mac(values.get("mac")))
    except ValueError:
        return values
    return {**{f: current[f] for f in FIELDS if f not in columns}, **values} if current else values


def import_csv(raw, existing=None, preferred=""):
    """Return the valid hosts, or raise Invalid listing every wrong line.

    `existing` maps MAC to host: columns missing from the file keep their current value.
    `preferred` is the separator chosen by the user; the common ones are recognised anyway.
    """
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="replace")
    header = text.split("\n", 1)[0]
    delimiter = max(preferred + ",;\t|", key=header.count)
    reader = csv.DictReader(io.StringIO(text, newline=""), delimiter=delimiter)
    try:
        columns = [(c or "").strip().lower() for c in reader.fieldnames or []]
        if "name" not in columns or "mac" not in columns:
            raise Invalid("The first line must contain the column names, at least name and mac")
        reader.fieldnames = columns
        hosts, errors, seen = [], [], {}
        for row in reader:
            values = {k: v for k, v in row.items() if k in FIELDS and isinstance(v, str)}
            if not any(v.strip() for v in values.values()):
                continue
            if len(hosts) >= MAX_ROWS:
                raise Invalid("A file can contain up to {count} hosts", count=MAX_ROWS)
            values = {k: v[1:] if v[:1] == "'" and v[1:2] in tuple("=+-@") else v for k, v in values.items()}
            try:
                item = host(_with_current(values, columns, existing or {}))
                if item["mac"] in seen:
                    raise Invalid("same MAC address as line {line}", line=seen[item["mac"]])
                seen[item["mac"]] = reader.line_num
                hosts.append(item)
            except Invalid as exc:
                errors.append(Msg("line {line}: {error}", line=reader.line_num, error=exc.text))
    except csv.Error as exc:
        raise Invalid("The file is not a valid CSV: {error}", error=str(exc)) from None
    if errors:
        if len(errors) > 5:
            raise Invalid("Nothing was imported. {errors} (and {count} more)", errors=errors[:5],
                          count=len(errors) - 5)
        raise Invalid("Nothing was imported. {errors}", errors=errors)
    if not hosts:
        raise Invalid("The file contains no hosts")
    return hosts
