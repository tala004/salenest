"""Database tables (6 in v1; favorites is deferred to phase 2)."""
from datetime import datetime, timezone

import hashlib
import hmac

from flask import current_app
from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from extensions import db


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), nullable=False)
    email = db.Column(db.String(254), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(256), nullable=False)
    city = db.Column(db.String(40), nullable=False)
    bio = db.Column(db.Text, default="")
    avatar = db.Column(db.String(64))   # profile photo filename in uploads/ (optional)

    phone = db.Column(db.String(20), default="")
    whatsapp = db.Column(db.String(20), default="")
    contact_email = db.Column(db.String(254), default="")
    social_link = db.Column(db.String(300), default="")
    show_phone = db.Column(db.Boolean, default=False, nullable=False)
    show_whatsapp = db.Column(db.Boolean, default=True, nullable=False)
    show_email = db.Column(db.Boolean, default=False, nullable=False)
    show_social = db.Column(db.Boolean, default=False, nullable=False)

    role = db.Column(db.String(10), default="seller", nullable=False)  # seller | admin
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    is_verified = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    products = db.relationship("Product", back_populates="seller", lazy="dynamic",
                               cascade="all, delete-orphan")

    @staticmethod
    def make_hash(password):
        return generate_password_hash(password)

    @staticmethod
    def check_hash(password_hash, password):
        return check_password_hash(password_hash, password)

    def set_password(self, password):
        self.password_hash = self.make_hash(password)

    def check_password(self, password):
        return self.check_hash(self.password_hash, password)

    def session_stamp(self):
        """Short value that changes with the password; part of the login cookie."""
        key = current_app.config["SECRET_KEY"].encode()
        return hmac.new(key, self.password_hash.encode(), hashlib.sha256).hexdigest()[:16]

    def get_id(self):
        return f"{self.id}:{self.session_stamp()}"

    @property
    def is_admin(self):
        return self.role == "admin"

    def visible_contacts(self):
        """Contact methods the seller chose to show (values are NOT exposed here)."""
        methods = []
        if self.show_whatsapp and self.whatsapp:
            methods.append("whatsapp")
        if self.show_phone and self.phone:
            methods.append("phone")
        if self.show_email and self.contact_email:
            methods.append("email")
        if self.show_social and self.social_link:
            methods.append("social")
        return methods

    def active_products_count(self):
        return self.products.filter_by(status="available").count()


class Category(db.Model):
    __tablename__ = "categories"

    id = db.Column(db.Integer, primary_key=True)
    name_ar = db.Column(db.String(60), nullable=False)
    name_en = db.Column(db.String(60), nullable=False)
    slug = db.Column(db.String(60), unique=True, nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    sort_order = db.Column(db.Integer, default=0, nullable=False)

    def name(self, lang):
        return self.name_ar if lang == "ar" else self.name_en


class Product(db.Model):
    __tablename__ = "products"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    category_id = db.Column(db.Integer, db.ForeignKey("categories.id"), nullable=False, index=True)
    title = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text, nullable=False)
    price = db.Column(db.Numeric(12, 2), nullable=False)
    currency = db.Column(db.String(3), default="ILS", nullable=False, index=True)
    condition = db.Column(db.String(12), nullable=False)
    status = db.Column(db.String(12), default="available", nullable=False, index=True)
    city = db.Column(db.String(40), nullable=False, index=True)
    is_negotiable = db.Column(db.Boolean, default=False, nullable=False)
    delivery_option = db.Column(db.String(12), default="unspecified", nullable=False)
    views = db.Column(db.Integer, default=0, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False, index=True)
    # Set explicitly when the seller edits (not on view counts).
    updated_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    sold_at = db.Column(db.DateTime)

    # ASSUMPTION (moderation): the spec asks for an internal reason and a
    # general reason shown to the seller, so two extra columns are kept here.
    hidden_reason = db.Column(db.String(20))   # general reason code (shown to seller)
    hidden_note = db.Column(db.Text)           # internal note (admin only)

    seller = db.relationship("User", back_populates="products")
    category = db.relationship("Category")
    images = db.relationship("Image", back_populates="product", order_by="Image.sort_order",
                             cascade="all, delete-orphan")
    reports = db.relationship("Report", back_populates="product", cascade="all, delete-orphan")
    contact_events = db.relationship("ContactEvent", cascade="all, delete-orphan")

    @property
    def main_image(self):
        return self.images[0] if self.images else None

    @property
    def price_display(self):
        value = self.price
        text = f"{value:,.0f}" if value == int(value) else f"{value:,.2f}"
        return text


class Image(db.Model):
    __tablename__ = "images"

    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=False, index=True)
    filename = db.Column(db.String(64), nullable=False)
    sort_order = db.Column(db.Integer, default=0, nullable=False)
    alt_text = db.Column(db.String(150), default="")
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    product = db.relationship("Product", back_populates="images")


class Report(db.Model):
    __tablename__ = "reports"

    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=False, index=True)
    reporter_token = db.Column(db.String(64), nullable=False)
    reason = db.Column(db.String(20), nullable=False)
    details = db.Column(db.Text, default="")
    status = db.Column(db.String(12), default="new", nullable=False, index=True)
    reviewed_by = db.Column(db.Integer, db.ForeignKey("users.id"))
    reviewed_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    product = db.relationship("Product", back_populates="reports")
    reviewer = db.relationship("User")


class ContactEvent(db.Model):
    """A click on WhatsApp / reveal phone / email / social. No personal data."""
    __tablename__ = "contact_events"

    id = db.Column(db.Integer, primary_key=True)
    # Nullable: reveals from a seller page are not tied to one product.
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), index=True)
    event_type = db.Column(db.String(12), nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
