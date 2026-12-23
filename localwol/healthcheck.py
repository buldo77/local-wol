import ssl
import sys
import urllib.request

from .config import Config

cfg = Config()
host = "127.0.0.1" if cfg.bind_address == "0.0.0.0" else cfg.bind_address
context = ssl._create_unverified_context() if cfg.https else None  # it only talks to itself
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=context))
try:
    opener.open(f"{'https' if cfg.https else 'http'}://{host}:{cfg.port}/healthz", timeout=4)
except OSError as exc:
    sys.exit(f"Not answering: {exc}")
