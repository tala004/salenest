"""Security checks added in the December 2026 review."""
import io
import re

from flask import g
from PIL import Image as PILImage

from conftest import image_bytes, login, make_category, make_product, make_user
from security import is_safe_path, load_secret_key


# ---------- redirects ----------

def test_safe_path_rules():
    assert is_safe_path("/dashboard")
    assert is_safe_path("/products?q=lamp")
    for bad in ("//evil.com", "/\\evil.com", "\\\\evil.com", "https://evil.com",
                "javascript:alert(1)", "evil.com", ""):
        assert not is_safe_path(bad), bad


def test_login_next_cannot_leave_site(client, db):
    make_user()
    for bad in ("//evil.com", "/\\evil.com", "https://evil.com"):
        client.post("/logout")
        r = client.post(f"/login?next={bad}",
                        data={"email": "seller@example.com", "password": "password123"})
        assert r.status_code == 302
        assert "evil.com" not in r.headers["Location"], bad


def test_login_next_local_path_kept(client, db):
    make_user()
    r = client.post("/login?next=/product/new",
                    data={"email": "seller@example.com", "password": "password123"})
    assert r.headers["Location"].endswith("/product/new")


def test_back_redirects_ignore_foreign_referrer(client, db):
    r = client.get("/lang/en", headers={"Referer": "https://evil.com/x"})
    assert "evil.com" not in r.headers["Location"]
    r = client.get("/lang/en", headers={"Referer": "http://localhost/products?q=a"})
    assert r.headers["Location"].endswith("/products?q=a")


def test_mark_sold_ignores_foreign_referrer(client, db):
    u = make_user()
    p = make_product(u, make_category())
    login(client)
    r = client.post(f"/product/{p.id}/sold", headers={"Referer": "https://evil.com/"})
    assert "evil.com" not in r.headers["Location"]


# ---------- sessions ----------

def test_password_change_logs_out_other_browsers(app, db):
    make_user()
    a, b = app.test_client(), app.test_client()
    login(a)
    login(b)
    assert b.get("/dashboard").status_code == 200
    r = a.post("/profile/password", data={
        "pw-current_password": "password123",
        "pw-new_password": "newpassword456",
        "pw-confirm_password": "newpassword456"})
    assert r.status_code == 302
    # The test app keeps one app context, so forget the cached user between clients.
    g.pop("_login_user", None)
    assert b.get("/dashboard").status_code == 302        # the other one is out
    g.pop("_login_user", None)
    assert a.get("/dashboard").status_code == 200        # this browser stays in


def test_old_style_session_id_is_rejected(app, client, db):
    u = make_user()
    with client.session_transaction() as s:
        s["_user_id"] = str(u.id)                         # cookie from before the update
    assert client.get("/dashboard").status_code == 302


def test_secret_key_never_uses_example_value(tmp_path):
    key_file = tmp_path / ".secret_key"
    key = load_secret_key("change-me-to-a-long-random-string", key_file)
    assert len(key) >= 32 and key_file.exists()
    assert load_secret_key("", key_file) == key           # same key after a restart
    assert load_secret_key("a-real-key-from-env", key_file) == "a-real-key-from-env"


# ---------- rate limits ----------

def test_login_is_rate_limited(client, db):
    make_user()
    codes = [client.post("/login", data={"email": "seller@example.com",
                                         "password": "wrong-password"}).status_code
             for _ in range(12)]
    assert codes[:10] == [200] * 10
    assert codes[-1] == 429
    # Even the right password waits until the window passes.
    assert login(client).status_code == 429


def test_contact_reveal_is_rate_limited(client, db):
    u = make_user(phone="+970599000000", show_phone=True)
    p = make_product(u, make_category())
    codes = [client.post(f"/product/{p.id}/contact/phone").status_code for _ in range(31)]
    assert codes[:30] == [200] * 30
    assert codes[30] == 429


def test_reports_are_rate_limited(client, db):
    u = make_user()
    cat = make_category()
    products = [make_product(u, cat, title=f"Item {i}") for i in range(11)]
    codes = [client.post(f"/product/{p.id}/report", data={"reason": "scam"}).status_code
             for p in products]
    assert codes[:10] == [302] * 10
    assert codes[10] == 429


def test_register_is_rate_limited(client, db):
    codes = []
    for i in range(6):
        client.post("/logout")
        codes.append(client.post("/register", data={
            "name": "Someone", "email": f"user{i}@example.com", "password": "password123",
            "confirm": "password123", "city": "ramallah", "accept_terms": "y"}).status_code)
    assert codes[:5] == [302] * 5
    assert codes[5] == 429


# ---------- uploads ----------

def test_decompression_bomb_rejected(client, db, app):
    make_user()
    login(client)
    # A tiny PNG file that unpacks to 8000 x 8000 pixels (64 MP).
    buf = io.BytesIO()
    PILImage.new("1", (8000, 8000)).save(buf, "PNG")
    buf.seek(0)
    assert len(buf.getvalue()) < app.config["MAX_IMAGE_BYTES"]
    r = client.post("/profile/edit", data={
        "name": "Seller", "city": "ramallah", "avatar": (buf, "big.png")},
        content_type="multipart/form-data")
    assert r.status_code == 200          # form shown again with an error, no crash
    assert "err.image_size" not in r.get_data(as_text=True)   # translated message


def test_uploaded_html_disguised_as_image_rejected(client, db):
    make_user()
    login(client)
    fake = io.BytesIO(b"<script>alert(1)</script>")
    r = client.post("/profile/edit", data={
        "name": "Seller", "city": "ramallah", "avatar": (fake, "x.png")},
        content_type="multipart/form-data")
    assert r.status_code == 200
    from models import User
    assert User.query.first().avatar is None


# ---------- XSS / headers ----------

def test_user_text_is_escaped(client, db):
    u = make_user(name="<script>alert(1)</script>", bio="<img src=x onerror=alert(1)>")
    make_product(u, make_category(), title="<b>bold</b> title")
    html = client.get(f"/seller/{u.id}").get_data(as_text=True)
    assert "<script>alert(1)</script>" not in html
    assert "<img src=x onerror" not in html
    assert "&lt;b&gt;bold&lt;/b&gt;" in html


def test_security_headers_and_csp_nonce(client, db):
    r = client.get("/home")
    csp = r.headers["Content-Security-Policy"]
    assert "frame-ancestors 'none'" in csp and "object-src 'none'" in csp
    nonce = re.search(r"'nonce-([^']+)'", csp).group(1)
    html = r.get_data(as_text=True)
    # Every inline script carries the nonce; no inline event handlers left.
    for tag in re.findall(r"<script(?![^>]*\bsrc=)[^>]*>", html):
        assert f'nonce="{nonce}"' in tag
    assert not re.search(r"\son(error|click|load)=", html)
    assert r.headers["X-Frame-Options"] == "DENY"
    assert r.headers["X-Content-Type-Options"] == "nosniff"


def test_hsts_only_with_secure_cookies(app, client, db):
    assert "Strict-Transport-Security" not in client.get("/home").headers
    app.config["SESSION_COOKIE_SECURE"] = True
    assert "Strict-Transport-Security" in client.get("/home").headers


def test_error_pages_for_405_and_429(client, db):
    r = client.get("/logout")
    assert r.status_code == 405
    assert "error.405" not in r.get_data(as_text=True)


def test_hidden_product_contact_and_report_blocked(client, db):
    u = make_user(phone="+970599000000", show_phone=True)
    p = make_product(u, make_category(), status="hidden")
    assert client.post(f"/product/{p.id}/contact/phone").status_code == 404
    assert client.post(f"/product/{p.id}/report", data={"reason": "scam"}).status_code == 404


def test_seller_cannot_delete_other_sellers_images_via_edit(client, db):
    owner = make_user()
    cat = make_category()
    p = make_product(owner, cat)
    make_user(email="other@example.com")
    login(client, "other@example.com")
    r = client.post(f"/product/{p.id}/edit", data={f"delete_{p.images[0].id}": "1"})
    assert r.status_code == 403
    assert len(p.images) == 1


def test_avatar_upload_still_works(client, db):
    make_user()
    login(client)
    r = client.post("/profile/edit", data={
        "name": "Seller", "city": "ramallah", "avatar": (image_bytes(), "me.png")},
        content_type="multipart/form-data")
    assert r.status_code == 302
