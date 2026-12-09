"""Small security helpers: safe redirects, a simple rate limiter, the secret key,
and the response headers (CSP and friends).

The rate limiter keeps its counters in memory. That is enough for one server
process (PythonAnywhere's free plan runs one), and counters reset on restart.
"""
import secrets
import threading
import time
from collections import deque
from functools import wraps
from pathlib import Path
from urllib.parse import urlparse

from flask import abort, current_app, g, request, url_for


# ---------- secret key ----------

PLACEHOLDER_KEYS = {"", "dev-only-change-me", "change-me-to-a-long-random-string"}


def load_secret_key(env_value, key_file):
    """Use SECRET_KEY from .env when it is real; otherwise create a random key
    once and keep it in a file next to the code (ignored by Git), so the site
    is never signed with a public, guessable key and logins survive restarts."""
    if env_value and env_value not in PLACEHOLDER_KEYS:
        return env_value
    path = Path(key_file)
    try:
        key = path.read_text(encoding="utf-8").strip()
        if len(key) >= 32:
            return key
    except OSError:
        pass
    key = secrets.token_hex(32)
    try:
        path.write_text(key, encoding="utf-8")
    except OSError:
        pass  # read-only folder: the key still works until the next restart
    return key


# ---------- redirects ----------

def is_safe_path(target):
    """A local path like /products?q=x, never //evil.com or /\\evil.com."""
    if not target or not target.startswith("/") or "\\" in target:
        return False
    if target.startswith("//"):
        return False
    parsed = urlparse(target)
    return not parsed.scheme and not parsed.netloc


def safe_next(target):
    return target if is_safe_path(target) else None


def back(default_endpoint, **values):
    """Go back to the page the user came from, but only inside this site."""
    referrer = request.referrer or ""
    host = request.host_url  # e.g. http://127.0.0.1:5000/
    for prefix in (host, host.replace("http://", "https://", 1)):
        if referrer.startswith(prefix):
            path = "/" + referrer[len(prefix):]
            if is_safe_path(path):
                return path
    return url_for(default_endpoint, **values)


# ---------- client IP ----------

def client_ip():
    """PythonAnywhere (and most hosts) put the visitor's address in X-Real-IP.
    Only trust it when TRUST_PROXY=1, otherwise anyone could fake it."""
    if current_app.config.get("TRUST_PROXY"):
        real = request.headers.get("X-Real-IP") or \
            (request.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
        if real:
            return real
    return request.remote_addr or "unknown"


# ---------- rate limiting ----------

class RateLimiter:
    def __init__(self):
        self._hits = {}
        self._lock = threading.Lock()

    def hit(self, key, limit, window):
        """Record one attempt; return False when the limit is already reached."""
        now = time.monotonic()
        with self._lock:
            hits = self._hits.setdefault(key, deque())
            while hits and hits[0] <= now - window:
                hits.popleft()
            if len(hits) >= limit:
                return False
            hits.append(now)
            if len(self._hits) > 20000:   # keep memory bounded
                self._prune(now, window)
            return True

    def _prune(self, now, window):
        for k in [k for k, v in self._hits.items() if not v or v[-1] <= now - window]:
            del self._hits[k]


def limiter():
    return current_app.extensions.setdefault("salenest_limiter", RateLimiter())


def allow(name, limit, window, extra=""):
    """True if this visitor may do `name` again now (False = slow down)."""
    if not current_app.config.get("RATELIMIT_ENABLED", True):
        return True
    return limiter().hit(f"{name}:{client_ip()}:{extra}", limit, window)


def rate_limited(name, limit, window):
    """Decorator for POST views: too many attempts => 429 page."""
    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            if request.method == "POST" and not allow(name, limit, window):
                abort(429)
            return view(*args, **kwargs)
        return wrapper
    return decorator


# ---------- headers ----------

def csp_nonce():
    if "csp_nonce" not in g:
        g.csp_nonce = secrets.token_urlsafe(16)
    return g.csp_nonce


def set_security_headers(response):
    h = response.headers
    h.setdefault("X-Content-Type-Options", "nosniff")
    h.setdefault("X-Frame-Options", "DENY")
    h.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    h.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=()")
    h.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    if response.mimetype == "text/html":
        h.setdefault("Content-Security-Policy", "; ".join([
            "default-src 'self'",
            f"script-src 'self' 'nonce-{csp_nonce()}'",
            "style-src 'self' https://fonts.googleapis.com",
            "font-src 'self' https://fonts.gstatic.com",
            "img-src 'self' data: blob:",
            "connect-src 'self'",
            "object-src 'none'",
            "base-uri 'self'",
            "frame-ancestors 'none'",
        ]))
    if current_app.config.get("SESSION_COOKIE_SECURE"):
        h.setdefault("Strict-Transport-Security", "max-age=31536000")
    return response
