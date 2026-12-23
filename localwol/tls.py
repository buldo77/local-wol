"""Certificate for HTTPS: the administrator's own, or one generated here."""
import json
import os
import subprocess

DAYS = 825  # the longest validity that Apple devices accept


def files(data_dir, addresses, names=""):
    """Return (certificate, key), creating or renewing the generated one when needed."""
    folder = os.path.join(data_dir, "tls")
    os.makedirs(folder, exist_ok=True)
    path = lambda name: os.path.join(folder, name)
    custom = path("custom.crt"), path("custom.key")
    if all(map(os.path.exists, custom)):
        return custom
    cert, key, info = path("generated.crt"), path("generated.key"), path("generated.json")
    hosts = sorted({n.strip().lower() for n in names.split(",") if n.strip()} | {"localhost"})
    alt = [f"DNS:{h}" for h in hosts] + [f"IP:{a}" for a in sorted({*addresses, "127.0.0.1"})]
    try:
        with open(info) as handle:
            same = json.load(handle) == alt
    except (OSError, ValueError):
        same = False
    if same and os.path.exists(key) and subprocess.run(
            ["openssl", "x509", "-in", cert, "-noout", "-checkend", str(30 * 86400)],
            capture_output=True).returncode == 0:
        return cert, key
    result = subprocess.run(
        ["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes",
         "-keyout", key, "-out", cert, "-days", str(DAYS), "-subj", "/CN=Local-WoL",
         "-addext", "subjectAltName=" + ",".join(alt), "-addext", "extendedKeyUsage=serverAuth"],
        capture_output=True, text=True)
    if result.returncode:
        raise SystemExit(f"The HTTPS certificate could not be created. Check TLS_NAMES. {result.stderr.strip()}")
    with open(info, "w") as handle:
        json.dump(alt, handle)
    print("New HTTPS certificate for " + ", ".join(alt), flush=True)
    return cert, key
