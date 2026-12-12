"""Functional tests from the spec's test list."""
import io
from urllib.parse import parse_qs, unquote, urlparse

from conftest import image_bytes, login, make_category, make_product, make_user
from models import ContactEvent, Product, Report, User


# ---------- accounts ----------

def register(client, email="new@example.com", **kw):
    data = dict(name="Tala", email=email, password="password123", confirm="password123",
                city="nablus", accept_terms="y")
    data.update(kw)
    return client.post("/register", data=data)


def test_register_valid_email(client, db):
    r = register(client)
    assert r.status_code == 302
    assert User.query.filter_by(email="new@example.com").one().role == "seller"


def test_register_invalid_email(client, db):
    r = register(client, email="not-an-email")
    assert r.status_code == 200
    assert User.query.count() == 0


def test_register_duplicate_email(client, db):
    make_user(email="dup@example.com")
    r = register(client, email="DUP@example.com")
    assert r.status_code == 200
    assert User.query.count() == 1


def test_register_requires_terms(client, db):
    r = register(client, accept_terms="")
    assert r.status_code == 200 and User.query.count() == 0


def test_password_is_hashed(client, db):
    register(client)
    u = User.query.one()
    assert u.password_hash != "password123" and u.check_password("password123")


def test_login_ok_and_wrong(client, db):
    make_user()
    assert login(client, password="wrong").status_code == 200
    r = login(client)
    assert r.status_code == 302 and r.headers["Location"].endswith("/dashboard")


def test_disabled_user_cannot_login(client, db):
    make_user(is_active=False)
    r = login(client)
    assert r.status_code == 200


# ---------- products ----------

def product_form(cat_id, **kw):
    data = dict(title="Used bike", description="A good bike, blue colour.", category_id=cat_id,
                condition="used", price="250", currency="ILS", price_type="negotiable",
                delivery_option="pickup", city="ramallah")
    data.update(kw)
    return data


def test_add_product_with_required_fields(client, db):
    make_user()
    cat = make_category()
    login(client)
    data = product_form(cat.id)
    data["photos"] = [(image_bytes(), "a.png"), (image_bytes("JPEG"), "b.jpg")]
    r = client.post("/product/new", data=data, content_type="multipart/form-data")
    assert r.status_code == 302
    p = Product.query.one()
    assert p.is_negotiable and p.currency == "ILS" and len(p.images) == 2
    assert p.images[0].filename.endswith(".webp")


def test_add_product_missing_fields(client, db):
    make_user()
    cat = make_category()
    login(client)
    data = product_form(cat.id, title="")
    data["photos"] = [(image_bytes(), "a.png")]
    r = client.post("/product/new", data=data, content_type="multipart/form-data")
    assert r.status_code == 200 and Product.query.count() == 0


def test_reject_bad_image_type(client, db):
    make_user()
    cat = make_category()
    login(client)
    data = product_form(cat.id)
    # A GIF renamed to .jpg: the real type is checked, not the extension.
    data["photos"] = [(image_bytes("GIF"), "fake.jpg")]
    r = client.post("/product/new", data=data, content_type="multipart/form-data")
    assert r.status_code == 200 and Product.query.count() == 0
    data["photos"] = [(io.BytesIO(b"not an image at all"), "x.png")]
    r = client.post("/product/new", data=data, content_type="multipart/form-data")
    assert Product.query.count() == 0


def test_reject_too_large_image(client, app, db):
    app.config["MAX_IMAGE_BYTES"] = 1000
    make_user()
    cat = make_category()
    login(client)
    data = product_form(cat.id)
    data["photos"] = [(image_bytes(size=(800, 800)), "big.png")]
    r = client.post("/product/new", data=data, content_type="multipart/form-data")
    assert r.status_code == 200 and Product.query.count() == 0


def test_reject_more_than_four_images(client, db):
    make_user()
    cat = make_category()
    login(client)
    data = product_form(cat.id)
    data["photos"] = [(image_bytes(), f"{i}.png") for i in range(5)]
    client.post("/product/new", data=data, content_type="multipart/form-data")
    assert Product.query.count() == 0


def test_seller_cannot_edit_others_product(client, db):
    owner = make_user(email="owner@example.com")
    make_user(email="other@example.com")
    p = make_product(owner, make_category())
    login(client, "other@example.com")
    assert client.get(f"/product/{p.id}/edit").status_code == 403
    assert client.post(f"/product/{p.id}/sold").status_code == 403
    assert client.post(f"/product/{p.id}/delete").status_code == 403
    assert db.session.get(Product, p.id).status == "available"


def test_mark_sold_hides_from_default_search(client, db):
    u = make_user()
    p = make_product(u, make_category(), title="Sold phone")
    login(client)
    client.post(f"/product/{p.id}/sold")
    assert db.session.get(Product, p.id).status == "sold"
    assert b"Sold phone" not in client.get("/products").data
    assert b"Sold phone" in client.get("/products?availability=sold").data


# ---------- browsing ----------

def test_search_and_filters_with_currency(client, db):
    u = make_user()
    cat = make_category()
    other = make_category("books")
    make_product(u, cat, title="Cheap phone ILS", price=50, currency="ILS")
    make_product(u, cat, title="Pricey phone ILS", price=900, currency="ILS")
    make_product(u, cat, title="Phone in dollars", price=60, currency="USD")
    make_product(u, other, title="Phone book", price=40, currency="ILS")

    html = client.get("/products?q=phone&category=phones&currency=ILS&min_price=10&max_price=100").data.decode()
    assert "Cheap phone ILS" in html
    assert "Pricey phone ILS" not in html
    assert "Phone in dollars" not in html      # other currency
    assert "Phone book" not in html            # other category

    html = client.get("/products?currency=ILS&sort=price_desc").data.decode()
    assert html.index("Pricey phone ILS") < html.index("Cheap phone ILS")


def test_price_range_ignored_without_currency(client, db):
    u = make_user()
    cat = make_category()
    make_product(u, cat, title="Expensive", price=5000)
    html = client.get("/products?max_price=10").data.decode()
    assert "Expensive" in html


def test_hidden_and_disabled_not_listed(client, db):
    u = make_user()
    bad = make_user(email="bad@example.com", is_active=False)
    cat = make_category()
    make_product(u, cat, title="Hidden one", status="hidden")
    make_product(bad, cat, title="Disabled seller item")
    html = client.get("/products?availability=all").data.decode()
    assert "Hidden one" not in html and "Disabled seller item" not in html


# ---------- contact & trust ----------

def test_contact_not_in_html_before_click(client, db):
    u = make_user(whatsapp="+970599111222", show_whatsapp=True, phone="0599333444",
                  show_phone=True, contact_email="hidden@example.com", show_email=False)
    p = make_product(u, make_category())
    html = client.get(f"/product/{p.id}").data.decode()
    assert "0599333444" not in html and "599111222" not in html and "hidden@example.com" not in html

    r = client.post(f"/product/{p.id}/contact/phone", headers={"Accept": "application/json"})
    assert r.json["value"] == "0599333444"
    assert client.post(f"/product/{p.id}/contact/email").status_code == 404  # not shown
    assert ContactEvent.query.filter_by(event_type="phone").count() == 1


def test_whatsapp_button_message(client, db):
    u = make_user(whatsapp="+970 599-111-222", show_whatsapp=True)
    p = make_product(u, make_category(), title="Blue chair", price=75, currency="USD")
    r = client.post(f"/product/{p.id}/contact/whatsapp")
    assert r.status_code == 302
    url = urlparse(r.headers["Location"])
    assert url.netloc == "wa.me" and url.path == "/970599111222"
    text = unquote(parse_qs(url.query)["text"][0])
    assert "Blue chair" in text and "75 $" in text and "SaleNest" in text
    assert f"/product/{p.id}" in text
    assert ContactEvent.query.filter_by(event_type="whatsapp").count() == 1


def test_report_reaches_admin(client, db):
    u = make_user()
    make_user(email="admin@example.com", role="admin")
    p = make_product(u, make_category(), title="Suspicious item")
    r = client.post(f"/product/{p.id}/report", data={"reason": "scam", "details": "asks for prepayment"})
    assert r.status_code == 302
    client.post(f"/product/{p.id}/report", data={"reason": "scam"})  # same browser: no duplicate
    assert Report.query.count() == 1

    login(client, "admin@example.com")
    html = client.get("/admin/reports").data.decode()
    assert "Suspicious item" in html and "asks for prepayment" in html


def test_admin_hides_product_and_seller_sees_reason(client, db):
    seller = make_user()
    make_user(email="admin@example.com", role="admin")
    p = make_product(seller, make_category(), title="Bad listing")
    login(client, "admin@example.com")
    client.post(f"/admin/products/{p.id}/hide", data={"reason": "prohibited", "note": "internal"})
    assert db.session.get(Product, p.id).status == "hidden"
    client.post("/logout")

    assert client.get(f"/product/{p.id}").status_code == 404     # public cannot see it
    login(client)
    html = client.get("/dashboard").data.decode()
    assert "Bad listing" in html and "internal" not in html   # general reason only


def test_admin_disables_user(client, db):
    seller = make_user()
    make_user(email="admin@example.com", role="admin")
    login(client, "admin@example.com")
    client.post(f"/admin/users/{seller.id}/toggle")
    assert db.session.get(User, seller.id).is_active is False


def test_normal_user_cannot_open_admin(client, db):
    make_user()
    assert client.get("/admin/").status_code == 302        # anonymous -> login
    login(client)
    assert client.get("/admin/").status_code == 403
    assert client.get("/admin/reports").status_code == 403


def test_social_link_must_be_http(client, db):
    make_user()
    login(client)
    r = client.post("/profile/edit", data={"name": "Seller", "city": "ramallah",
                                           "social_link": "javascript:alert(1)", "show_social": "y"})
    assert r.status_code == 200
    assert User.query.one().social_link == ""


# ---------- languages ----------

def test_language_switch_and_direction(client, db):
    html = client.get("/").data.decode()
    assert 'dir="rtl"' in html and 'lang="ar"' in html
    client.get("/lang/en")
    html = client.get("/").data.decode()
    assert 'dir="ltr"' in html and 'lang="en"' in html


def test_translation_files_have_same_keys():
    import json
    from pathlib import Path
    base = Path(__file__).resolve().parents[1] / "translations"
    ar = json.loads((base / "ar.json").read_text(encoding="utf-8"))
    en = json.loads((base / "en.json").read_text(encoding="utf-8"))
    assert set(ar) == set(en)


# ---------- landing calls to action ----------

def _cta_band(html):
    return html[html.index('class="lp-cta-band'):html.index("</section>", html.index('class="lp-cta-band'))]


def test_landing_start_selling_links(client, db):
    band = _cta_band(client.get("/").data.decode())
    assert 'href="/home"' in band          # Enter the market
    assert 'href="/register"' in band      # Start selling, logged out
    make_user()
    login(client)
    html = client.get("/").data.decode()
    assert 'href="/product/new"' in _cta_band(html)
    assert html.count('href="/product/new"') >= 2   # hero button too
    assert client.get("/product/new").status_code == 200


def test_landing_cta_band_decoration_does_not_block_clicks():
    from pathlib import Path
    css = (Path(__file__).resolve().parents[1] / "static/css/landing.css").read_text(encoding="utf-8")
    rule = css[css.index(".lp-cta-band::before"):]
    assert "pointer-events: none" in rule[:rule.index("}")]
