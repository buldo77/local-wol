"""Magic packets, NAS network discovery and online checks."""
import ipaddress
import re
import socket
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import psutil

from .i18n import Explained, Msg

# Container and VPN interfaces: no sleeping machine lives there.
SKIP = re.compile(r"^(lo|docker|veth|br-|lxc|lxd|virbr|cni|flannel|tun|tap|wg|tailscale)")
LIMITED = "255.255.255.255"


def normalize_mac(text):
    digits = re.sub(r"[\s:.\-]", "", text or "").lower()
    if not re.fullmatch(r"[0-9a-f]{12}", digits):
        raise ValueError(Msg("MAC address must have 12 hexadecimal digits, for example 00:11:22:aa:bb:cc"))
    if digits in ("0" * 12, "f" * 12) or int(digits[:2], 16) & 1:
        raise ValueError(Msg("That MAC address does not belong to a single network card"))
    return ":".join(digits[i:i + 2] for i in range(0, 12, 2))


def magic_packet(mac):
    return b"\xff" * 6 + bytes.fromhex(mac.replace(":", "")) * 16


def attached_networks(only=""):
    """IPv4 networks directly attached to the container (or to the NAS, with host networking)."""
    wanted = {name.strip() for name in only.split(",") if name.strip()}
    stats = psutil.net_if_stats()
    found = []
    for name, addresses in sorted(psutil.net_if_addrs().items()):
        if (name not in wanted) if wanted else SKIP.match(name):
            continue
        if name in stats and not stats[name].isup:
            continue
        for item in addresses:
            if item.family != socket.AF_INET or not item.netmask:
                continue
            iface = ipaddress.ip_interface(f"{item.address}/{item.netmask}")
            if iface.is_link_local or iface.network.prefixlen > 30:
                continue
            found.append({
                "interface": name,
                "address": str(iface.ip),
                "network": str(iface.network),
                "broadcast": str(iface.network.broadcast_address),
            })
    return found


def is_attached(ip, networks):
    return any(ipaddress.ip_address(ip) in ipaddress.ip_network(n["network"]) for n in networks)


def send_magic(mac, broadcast, port, networks, repeat=3):
    """Send the packet and return the destinations that accepted it."""
    if broadcast and broadcast != LIMITED:
        targets = [("", broadcast)]
    else:
        targets = [(n["address"], n["broadcast"]) for n in networks] or [("", LIMITED)]
    packet, sent, errors = magic_packet(mac), [], []
    for source, destination in targets:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                if source:
                    sock.bind((source, 0))
                for attempt in range(repeat):
                    if attempt:
                        time.sleep(0.1)
                    sock.sendto(packet, (destination, port))
            sent.append(destination)
        except OSError as exc:
            errors.append(f"{destination}: {exc.strerror or exc}")
    if not sent:
        raise OSError("; ".join(errors))
    return sent


class UnknownName(Explained):
    """The host name cannot be turned into a usable address."""


def resolve(address):
    """IPv4 address for an IP or a host name, asked to the DNS each time (DHCP can change it)."""
    try:
        return str(ipaddress.IPv4Address(address))
    except ValueError:
        pass
    try:
        found = socket.getaddrinfo(address, None, socket.AF_INET, socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError):
        raise UnknownName("The name {name} is not known to the DNS server", name=address) from None
    ip = ipaddress.IPv4Address(found[0][4][0])
    if ip.is_loopback or ip.is_multicast or ip.is_unspecified:
        raise UnknownName("The name {name} points to {ip}, which is not a machine on your network",
                          name=address, ip=str(ip))
    return str(ip)


def check(method, address, port):
    """{online: True/False/None, error: text or None, ip: address checked or None}."""
    if method == "none" or not address:
        return {"online": None, "error": None, "ip": None}
    try:
        ip = resolve(address)
    except UnknownName as exc:
        return {"online": False, "error": exc.text, "ip": None}
    return {"online": is_online(method, ip, port), "error": None, "ip": ip}


def is_online(method, address, port):
    """True/False, or None when the host has no check configured. A name that cannot be resolved is off."""
    if method == "none" or not address:
        return None
    try:
        ip = resolve(address)
    except UnknownName:
        return False
    if method == "tcp":
        # Only an open port counts: a refusal can come from a firewall on the way.
        try:
            with socket.create_connection((ip, port), timeout=1.5):
                return True
        except OSError:
            return False
    try:
        return subprocess.run(
            ["ping", "-n", "-c", "1", "-W", "1", ip],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=4,
        ).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


class StatusCache:
    """Runs checks in parallel and reuses recent answers across open pages."""

    def __init__(self, ttl=8):
        self.ttl, self.items, self.lock = ttl, {}, threading.Lock()
        self.pool = ThreadPoolExecutor(32, thread_name_prefix="status")

    def _future(self, key):
        now = time.monotonic()
        with self.lock:
            self.items = {k: v for k, v in self.items.items() if now - v[0] < 60}
            item = self.items.get(key)
            if not item or (item[1].done() and now - item[0] > self.ttl):
                item = (now, self.pool.submit(check, *key))
                self.items[key] = item
            return item[1]

    def check(self, hosts):
        futures = {h["id"]: self._future((h["check_method"], h["ip"], h["check_port"])) for h in hosts}
        return {host_id: future.result() for host_id, future in futures.items()}
