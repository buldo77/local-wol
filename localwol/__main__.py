import logging
import os
import signal

from waitress import serve

from .config import Config
from .web import create_app

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    # As the first process of the container, Python would ignore the stop request. Leaving at once is
    # safe: the database is transactional and a wake in progress is closed at the next start.
    signal.signal(signal.SIGTERM, lambda *_: os._exit(0))
    cfg = Config()
    app = create_app(cfg)
    # waitress drops X-Forwarded-* by default, which would make every client look like the proxy.
    serve(app, host=cfg.bind_address, port=cfg.port, threads=12, ident=None,
          clear_untrusted_proxy_headers=not cfg.trust_proxy)
