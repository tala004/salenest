"""Tiny translation layer: UI strings live in translations/ar.json and en.json.

Templates call t("key") or t("key", name=...). Unknown keys fall back to
English, then to the key itself, so a missing string is visible but harmless.
"""
import json
from pathlib import Path

from flask import current_app, session

_TRANSLATIONS = {}
_DIR = Path(__file__).resolve().parent / "translations"


def load_translations():
    for path in _DIR.glob("*.json"):
        with open(path, encoding="utf-8") as fh:
            _TRANSLATIONS[path.stem] = json.load(fh)


def get_lang():
    langs = current_app.config["LANGUAGES"]
    lang = session.get("lang")
    if lang in langs:
        return lang
    # ASSUMPTION: Arabic is the default until the visitor switches language.
    return current_app.config["DEFAULT_LANGUAGE"]


def translate(key, lang=None, **kwargs):
    lang = lang or get_lang()
    text = _TRANSLATIONS.get(lang, {}).get(key)
    if text is None:
        text = _TRANSLATIONS.get("en", {}).get(key, key)
    if kwargs:
        try:
            text = text.format(**kwargs)
        except (KeyError, IndexError):
            pass
    return text


def has_key(key):
    return key in _TRANSLATIONS.get("en", {})
