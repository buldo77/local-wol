"""Validation of user input, shared by the forms and the CSV import."""
import csv
import io
import ipaddress
import re
from datetime import datetime

from .net import normalize_mac
from .wake import slot

FIELDS = ["name", "mac", "ip", "broadcast", "port", "check_method", "check_port", "notes"]
MAX_ROWS = 1000


class Invalid(ValueError):
    pass


def _port(text, label):
    if not re.fullmatch(r"[0-9]{1,5}", text) or not 1 <= int(text) <= 65535:
        raise Invalid(f"{label} must be a number from 1 to 65535")
    return int(text)


def _ipv4(text, label):
    try:
        return ipaddress.IPv4Address(text)
    except ValueError:
        raise Invalid(f"{label} must be an IPv4 address, for example 192.168.1.20") from None


def host(data):
    get = lambda key: " ".join(str(data.get(key) or "").split())
    name, ip, broadcast = get("name"), get("ip"), get("broadcast")
    if not 1 <= len(name) <= 60:
        raise Invalid("Name must have 1 to 60 characters")
    try:
        mac = normalize_mac(get("mac"))
    except ValueError as exc:
        raise Invalid(str(exc)) from None
    if ip:
        address = _ipv4(ip, "IP address")
        if address.is_loopback or address.is_multicast or address.is_unspecified or address.is_reserved:
            raise Invalid("IP address must belong to a machine on your network")
    if broadcast:
        address = _ipv4(broadcast, "Broadcast address")
        if address.is_loopback or address.is_multicast or address.is_unspecified:
            raise Invalid("Broadcast address is not usable, for example enter 192.168.1.255")
    method = get("check_method").lower() or "none"
    if method not in ("none", "ping", "tcp"):
        raise Invalid("Online check must be none, ping or tcp")
    if method != "none" and not ip:
        raise Invalid("The online check needs the IP address of the host")
    if method == "tcp" and not get("check_port"):
        raise Invalid("Enter the TCP port to check, for example 3389 or 22")
    notes = get("notes")
    if len(notes) > 200:
        raise Invalid("Notes can have up to 200 characters")
    return {
        "name": name, "mac": mac, "ip": ip, "broadcast": broadcast,
        "port": _port(get("port") or "9", "WoL port"),
        "check_method": method,
        "check_port": _port(get("check_port"), "TCP port") if method == "tcp" else None,
        "notes": notes,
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


def export_csv(rows):
    out = io.StringIO()
    writer = csv.writer(out)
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


def import_csv(raw, existing=None):
    """Return the valid hosts, or raise Invalid listing every wrong line.

    `existing` maps MAC to host: columns missing from the file keep their current value.
    """
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="replace")
    header = text.split("\n", 1)[0]
    delimiter = max(",;\t", key=header.count)
    reader = csv.DictReader(io.StringIO(text, newline=""), delimiter=delimiter)
    try:
        columns = [(c or "").strip().lower() for c in reader.fieldnames or []]
        if "name" not in columns or "mac" not in columns:
            raise Invalid("The first line must contain the column names, at least name and mac")
        reader.fieldnames = columns
        hosts, errors, seen = [], [], {}
        for row in reader:
            if len(hosts) >= MAX_ROWS:
                raise Invalid(f"A file can contain up to {MAX_ROWS} hosts")
            values = {k: v for k, v in row.items() if k in FIELDS and isinstance(v, str)}
            if not any(v.strip() for v in values.values()):
                continue
            values = {k: v[1:] if v[:1] == "'" and v[1:2] in tuple("=+-@") else v for k, v in values.items()}
            try:
                item = host(_with_current(values, columns, existing or {}))
                if item["mac"] in seen:
                    raise Invalid(f"same MAC address as line {seen[item['mac']]}")
                seen[item["mac"]] = reader.line_num
                hosts.append(item)
            except Invalid as exc:
                errors.append(f"line {reader.line_num}: {exc}")
    except csv.Error as exc:
        raise Invalid(f"The file is not a valid CSV: {exc}") from None
    if errors:
        more = f" (and {len(errors) - 5} more)" if len(errors) > 5 else ""
        raise Invalid("Nothing was imported. " + "; ".join(errors[:5]) + more)
    if not hosts:
        raise Invalid("The file contains no hosts")
    return hosts
