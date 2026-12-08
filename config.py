"""SaleNest settings. Secrets come from .env (see .env.example)."""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-change-me")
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

    SITE_URL = os.environ.get("SITE_URL", "")  # used in WhatsApp messages if set


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    WTF_CSRF_ENABLED = False
    SECRET_KEY = "test"
