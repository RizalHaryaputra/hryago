import os
import secrets
from pathlib import Path
from urllib.parse import urlparse

from dotenv import load_dotenv

load_dotenv()

RESERVED_SLUGS = frozenset(
    {
        "admin",
        "api",
        "login",
        "logout",
        "health",
        "static",
        "favicon.ico",
        "favicon.svg",
        "manifest.webmanifest",
        "sw.js",
        "robots.txt",
        "sitemap.xml",
    }
)


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


class Settings:
    def __init__(self) -> None:
        self.base_url: str = os.getenv("BASE_URL", "https://go.hryalabs.web.id").rstrip("/")
        self.root_redirect_url: str = os.getenv("ROOT_REDIRECT_URL", "https://hryalabs.web.id").strip()
        self.db_path: Path = Path(os.getenv("DB_PATH", "./data/shortlink.db"))
        self.admin_user: str = os.getenv("ADMIN_USER", "admin")
        self.admin_pass: str = os.getenv("ADMIN_PASS", "admin123")
        # Generate an ephemeral secret when unset so local runs still sign cookies safely.
        self.secret_key: str = os.getenv("SECRET_KEY") or secrets.token_hex(32)
        self.cookie_secure: bool = _env_bool("COOKIE_SECURE", False)
        self.session_max_age: int = int(os.getenv("SESSION_MAX_AGE", str(60 * 60 * 24 * 7)))

    @property
    def base_host(self) -> str:
        return (urlparse(self.base_url).hostname or "").lower()


settings = Settings()
