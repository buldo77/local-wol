import http.server
import logging
import os
import re
import ssl
import threading

from gunicorn.app.base import BaseApplication

from . import backup, net, tls
from .config import Config
from .web import create_app

log = logging.getLogger("localwol")


def redirect_server(cfg):
    """Send http:// visitors to https://."""
    suffix = "" if cfg.port == 443 else f":{cfg.port}"

    class Handler(http.server.BaseHTTPRequestHandler):
        timeout = 10

        def do_GET(self):
            host = re.sub(r":\d+$", "", self.headers.get("Host", ""))
            if not re.fullmatch(r"[A-Za-z0-9.-]{1,253}", host):
                self.send_error(400)
                return
            self.send_response(302)
            self.send_header("Location", f"https://{host}{suffix}/")
            self.send_header("Content-Length", "0")
            self.end_headers()

        do_HEAD = do_GET

        def log_message(self, *_):
            pass

    try:
        server = http.server.ThreadingHTTPServer((cfg.bind_address, cfg.http_redirect_port), Handler)
    except OSError as exc:
        log.warning("No redirect from http on port %s: %s", cfg.http_redirect_port, exc.strerror)
        return
    threading.Thread(target=server.serve_forever, name="redirect", daemon=True).start()


class Server(BaseApplication):
    def __init__(self, cfg, options):
        self.app_cfg, self.options = cfg, options
        super().__init__()

    def load_config(self):
        for key, value in self.options.items():
            self.cfg.set(key, value)

    def load(self):
        # Runs in the only worker, where the scheduler and the wake threads must live.
        app = create_app(self.app_cfg)
        if self.app_cfg.https and self.app_cfg.http_redirect_port:
            redirect_server(self.app_cfg)
        return app


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    os.umask(0o077)
    cfg = Config()
    cfg.tz  # an unknown TZ must stop the start
    options = {
        "bind": f"{cfg.bind_address}:{cfg.port}", "workers": 1, "worker_class": "gthread", "threads": 12,
        "timeout": 60, "graceful_timeout": 2, "control_socket_disable": True, "worker_tmp_dir": "/dev/shm",
        # Leaving at once is safe: the database is transactional and a wake in progress is closed at
        # the next start. Waiting for it could take minutes.
        "worker_exit": lambda server, worker: os._exit(0),
    }
    backup.apply_restore(cfg)  # before the certificate is read
    addresses = [n["address"] for n in net.attached_networks(cfg.interfaces)]
    if cfg.https:
        cert, key = tls.files(cfg.data_dir, addresses, cfg.tls_names)
        try:
            ssl.create_default_context(ssl.Purpose.CLIENT_AUTH).load_cert_chain(cert, key)
        except (OSError, ssl.SSLError) as exc:
            raise SystemExit(f"The HTTPS certificate {cert} cannot be used: {exc}") from None
        options.update(certfile=cert, keyfile=key)
    scheme, usual = ("https", 443) if cfg.https else ("http", 80)
    port = "" if cfg.port == usual else f":{cfg.port}"
    hosts = addresses if cfg.bind_address == "0.0.0.0" else [cfg.bind_address]
    for host in hosts or ["localhost"]:
        log.info("Open %s://%s%s", scheme, host, port)
    Server(cfg, options).run()


if __name__ == "__main__":
    main()
