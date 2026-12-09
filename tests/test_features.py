"""Tests for the landing page, price sorting, admin report actions and seller profile photos."""
import os

from sqlalchemy import create_engine, inspect, text

from conftest import image_bytes, login, make_category, make_product, make_user
from models import User


# ---------- landing page ----------

def test_landing_page_is_in_front_of_the_market(client, db):
    u = make_user()
    make_product(u, make_category(), title="Pastel lamp")
    html = client.get("/").data.decode()
    assert 'class="landing"' in html
    assert 'href="/home"' in html                      # "enter the market"
    assert "Pastel lamp" in html                       # live product in the hero
    assert 'data-count="1"' in html                    # live numbers
    home = client.get("/home").data.decode()
    assert 'class="landing"' not in home and "Pastel lamp" in home


def test_landing_in_both_languages_and_empty_db(client, db):
    html = client.get("/").data.decode()               # no products at all
    assert 'dir="rtl"' in html and "ادخل السوق" in html
    client.get("/lang/en")
    html = client.get("/").data.decode()
    assert 'dir="ltr"' in html and "Enter the market" in html


# ---------- price sort ----------

def test_price_sort_works_without_currency(client, db):
    u = make_user()
    cat = make_category()
    make_product(u, cat, title="Mid shekel", price=300, currency="ILS")
    make_product(u, cat, title="Cheap shekel", price=20, currency="ILS")
    make_product(u, cat, title="Top shekel", price=900, currency="ILS")
    make_product(u, cat, title="Some dollars", price=5, currency="USD")

    html = client.get("/products?sort=price_asc").data.decode()
    assert 'value="price_asc" selected' in html          # the choice is kept
    order = [html.index(t) for t in ("Cheap shekel", "Mid shekel", "Top shekel", "Some dollars")]
    assert order == sorted(order)                        # ILS cheapest first, then USD

    html = client.get("/products?sort=price_desc").data.decode()
    order = [html.index(t) for t in ("Top shekel", "Mid shekel", "Cheap shekel", "Some dollars")]
    assert order == sorted(order)


def test_sort_options_are_not_disabled(client, db):
    html = client.get("/products").data.decode()
    start = html.index('id="sort"')
    select = html[start:html.index("</select>", start)]
    assert "disabled" not in select


# ---------- admin reports layout ----------

def test_admin_report_actions_grouped(client, db):
    from models import Report
    u = make_user()
    make_user(email="admin@example.com", role="admin")
    p = make_product(u, make_category())
    db.session.add(Report(product_id=p.id, reason="scam", reporter_token="t"))
    db.session.commit()
    login(client, "admin@example.com")
    html = client.get("/admin/reports").data.decode()
    assert 'class="control-group"' in html and 'class="hide-box"' in html


# ---------- seller profile & photo ----------

def profile_data(**kw):
    data = {"name": "New Name", "city": "nablus", "bio": "Hello"}
    data.update(kw)
    return data


def test_seller_edits_profile_and_uploads_photo(client, app, db):
    make_user()
    login(client)
    r = client.post("/profile/edit", data=profile_data(avatar=(image_bytes("JPEG", (800, 400)), "me.jpg")),
                    content_type="multipart/form-data")
    assert r.status_code == 302
    user = User.query.one()
    assert user.name == "New Name" and user.city == "nablus" and user.avatar
    first = user.avatar
    path = os.path.join(app.config["UPLOAD_FOLDER"], first)
    from PIL import Image
    with Image.open(path) as img:
        assert img.size[0] == img.size[1]                 # cropped square
    assert first in client.get(f"/seller/{user.id}").data.decode()

    # Replacing the photo deletes the old file.
    client.post("/profile/edit", data=profile_data(avatar=(image_bytes("PNG"), "b.png")),
                content_type="multipart/form-data")
    assert User.query.one().avatar != first and not os.path.exists(path)

    # Removing it.
    client.post("/profile/edit", data=profile_data(remove_avatar="y"), content_type="multipart/form-data")
    assert User.query.one().avatar is None


def test_profile_photo_rejects_non_images(client, db):
    make_user()
    login(client)
    r = client.post("/profile/edit", data=profile_data(avatar=(image_bytes("GIF"), "x.gif")),
                    content_type="multipart/form-data")
    assert r.status_code == 200
    user = User.query.one()
    assert user.avatar is None and user.name == "Seller"   # nothing saved


def test_seller_changes_password(client, db):
    make_user()
    login(client)
    r = client.post("/profile/password", data={"pw-current_password": "wrong-one",
                                               "pw-new_password": "newpass123",
                                               "pw-confirm_password": "newpass123"})
    assert r.status_code == 200 and User.query.one().check_password("password123")
    r = client.post("/profile/password", data={"pw-current_password": "password123",
                                               "pw-new_password": "newpass123",
                                               "pw-confirm_password": "newpass123"})
    assert r.status_code == 302 and User.query.one().check_password("newpass123")


def test_old_database_gets_avatar_column(tmp_path):
    from app import create_app
    from config import TestConfig
    db_file = tmp_path / "old.db"
    engine = create_engine(f"sqlite:///{db_file}")
    with engine.begin() as conn:     # a v1 users table without the avatar column
        conn.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY, name VARCHAR(80))"))
    engine.dispose()

    class Cfg(TestConfig):
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{db_file}"
        UPLOAD_FOLDER = str(tmp_path / "up")
    create_app(Cfg)
    columns = {c["name"] for c in inspect(create_engine(f"sqlite:///{db_file}")).get_columns("users")}
    assert "avatar" in columns
