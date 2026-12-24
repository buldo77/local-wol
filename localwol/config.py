import os
from dataclasses import dataclass, field
from zoneinfo import ZoneInfo


def _bool(name, default):
    value = os.environ.get(name, "").strip().lower()
    return default if not value else value in ("1", "true", "yes", "on")


def _int(name, default):
    return int(os.environ.get(name, "").strip() or default)


@dataclass
class Config:
    data_dir: str = field(default_factory=lambda: os.environ.get("DATA_DIR") or "/data")
    bind_address: str = field(default_factory=lambda: os.environ.get("BIND_ADDRESS") or "0.0.0.0")
    port: int = field(default_factory=lambda: _int("PORT", 443))
    https: bool = field(default_factory=lambda: _bool("HTTPS", True))
    http_redirect_port: int = field(default_factory=lambda: _int("HTTP_REDIRECT_PORT", 0))
    tls_names: str = field(default_factory=lambda: os.environ.get("TLS_NAMES") or "")
    tz_name: str = field(default_factory=lambda: os.environ.get("TZ") or "UTC")
    admin_username: str = field(default_factory=lambda: os.environ.get("ADMIN_USERNAME", "").strip() or "local-admin")
    admin_password: str = field(default_factory=lambda: os.environ.get("ADMIN_PASSWORD") or "")
    require_2fa: bool = field(default_factory=lambda: _bool("REQUIRE_2FA", True))
    cookie_secure: bool = field(default_factory=lambda: _bool("COOKIE_SECURE", True))
    trust_proxy: bool = field(default_factory=lambda: _bool("TRUST_PROXY", False))
    session_hours: int = field(default_factory=lambda: _int("SESSION_HOURS", 12))
    wake_timeout: int = field(default_factory=lambda: _int("WAKE_TIMEOUT_SECONDS", 180))
    log_days: int = field(default_factory=lambda: _int("LOG_RETENTION_DAYS", 365))
    interfaces: str = field(default_factory=lambda: os.environ.get("WOL_INTERFACES") or "")
    backup_mount: str = "/backup"
    background: bool = True

    @property
    def tz(self):
        return ZoneInfo(self.tz_name)

    @property
    def db_path(self):
        return os.path.join(self.data_dir, "localwol.db")
