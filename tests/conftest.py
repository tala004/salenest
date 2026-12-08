import io
import sys
from decimal import Decimal
from pathlib import Path

import pytest
from PIL import Image as PILImage

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import create_app  # noqa: E402
from config import TestConfig  # noqa: E402
from extensions import db as _db  # noqa: E402
from models import Category, Image, Product, User  # noqa: E402


@pytest.fixture
def app(tmp_path):
    class Cfg(TestConfig):
        UPLOAD_FOLDER = str(tmp_path / "uploads")
    app = create_app(Cfg)
    with app.app_context():
        _db.create_all()
        yield app
        _db.session.remove()
        _db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def db(app):
    return _db


def make_user(email="seller@example.com", password="password123", role="seller", **kw):
    u = User(name=kw.pop("name", "Seller"), email=email, city=kw.pop("city", "ramallah"),
             role=role, **kw)
    u.set_password(password)
    _db.session.add(u)
    _db.session.commit()
    return u


def make_category(slug="phones"):
    c = Category(slug=slug, name_ar="موبايلات", name_en="Phones")
    _db.session.add(c)
    _db.session.commit()
    return c


def make_product(user, category, **kw):
    data = dict(title="Test phone", description="A phone in good condition.",
                price=Decimal("100"), currency="ILS", condition="used", city="ramallah")
    data.update(kw)
    p = Product(user_id=user.id, category_id=category.id, **data)
    p.images.append(Image(filename="x.webp", sort_order=0))
    _db.session.add(p)
    _db.session.commit()
    return p


def image_bytes(fmt="PNG", size=(50, 40)):
    buf = io.BytesIO()
    PILImage.new("RGB", size, "#17645F").save(buf, fmt)
    buf.seek(0)
    return buf


def login(client, email="seller@example.com", password="password123"):
    return client.post("/login", data={"email": email, "password": password})
