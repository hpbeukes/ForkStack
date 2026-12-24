import os


def _bool(name, default=False):
    return os.environ.get(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


def _database_url():
    if os.environ.get("DATABASE_URL"):
        return os.environ["DATABASE_URL"]
    from urllib.parse import quote_plus

    user = quote_plus(os.environ.get("MYSQL_USER", "forkstack"))
    pw = quote_plus(os.environ.get("MYSQL_PASSWORD", ""))
    host = os.environ.get("MYSQL_HOST", "db")
    name = os.environ.get("MYSQL_DATABASE", "forkstack")
    return f"mysql+pymysql://{user}:{pw}@{host}:3306/{name}?charset=utf8mb4"


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "")
    SQLALCHEMY_DATABASE_URI = _database_url()
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True, "pool_recycle": 1800}
    MAX_IMAGE_MB = int(os.environ.get("FORKSTACK_MAX_IMAGE_MB", "5"))
    # Large enough for a 10 MB import file; image size is checked separately in process_image.
    MAX_CONTENT_LENGTH = max(MAX_IMAGE_MB + 1, 11) * 1024 * 1024
    # The import preview posts several fields per recipe (up to 2000 recipes).
    MAX_FORM_PARTS = 20000
    MAX_FORM_MEMORY_SIZE = 8 * 1024 * 1024
    VERSION = os.environ.get("FORKSTACK_VERSION", "dev")
    IMAGE_MAX_PX = 1600
    MIN_PASSWORD_LENGTH = 10
    HTTPS = _bool("FORKSTACK_HTTPS")
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = HTTPS
    REMEMBER_COOKIE_SECURE = HTTPS
    REMEMBER_COOKIE_HTTPONLY = True
    RATELIMIT_STORAGE_URI = "memory://"
    LOGIN_RATE_LIMIT = "10 per minute"
    ADMIN_EMAIL = os.environ.get("FORKSTACK_ADMIN_EMAIL", "").strip().lower()
    ADMIN_PASSWORD = os.environ.get("FORKSTACK_ADMIN_PASSWORD", "")
