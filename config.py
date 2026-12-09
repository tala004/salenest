"""SaleNest settings. Secrets come from .env (see .env.example)."""
import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

from security import load_secret_key

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


class Config:
    # A missing or example key is replaced by a random one kept in .secret_key.
    SECRET_KEY = load_secret_key(os.environ.get("SECRET_KEY", ""), BASE_DIR / ".secret_key")
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", f"sqlite:///{BASE_DIR / 'salenest.db'}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Uploads (kept out of Git, see .gitignore)
    UPLOAD_FOLDER = os.environ.get("UPLOAD_FOLDER", str(BASE_DIR / "uploads"))
    MAX_IMAGES_PER_PRODUCT = 4
    MAX_IMAGE_BYTES = 5 * 1024 * 1024          # 5 MB for each image
    MAX_CONTENT_LENGTH = 22 * 1024 * 1024      # whole request: 4 images + form
    IMAGE_MAX_SIDE = 1600                      # main image, px
    THUMB_MAX_SIDE = 480                       # card thumbnail, px
    MAX_ACTIVE_PRODUCTS_PER_SELLER = 50

    # Browsing
    PER_PAGE_OPTIONS = (12, 24)
    DEFAULT_PER_PAGE = 12

    # Languages
    LANGUAGES = ("ar", "en")
    DEFAULT_LANGUAGE = "ar"

    # Cookies
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SECURE = os.environ.get("COOKIE_SECURE", "0") == "1"
    REMEMBER_COOKIE_SECURE = SESSION_COOKIE_SECURE
    REMEMBER_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_DURATION = timedelta(days=30)
    PERMANENT_SESSION_LIFETIME = timedelta(days=30)

    # Behind PythonAnywhere's proxy set TRUST_PROXY=1 so rate limits see the
    # visitor's real address (X-Real-IP). Leave it off when running locally.
    TRUST_PROXY = os.environ.get("TRUST_PROXY", "0") == "1"
    RATELIMIT_ENABLED = True

    SITE_URL = os.environ.get("SITE_URL", "")  # used in WhatsApp messages if set


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    WTF_CSRF_ENABLED = False
    SECRET_KEY = "test"
