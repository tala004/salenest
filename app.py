"""SaleNest: create and run the Flask app.

    flask --app app init-db         # create tables
    flask --app app seed            # demo data (see seed.py)
    flask --app app create-admin    # make an admin account
    flask --app app run --debug
"""
import os

import click
from flask import (Flask, abort, flash, redirect, render_template, request,
                   send_from_directory, session, url_for)
from flask_login import current_user
from flask_wtf.csrf import CSRFError
from markupsafe import Markup
from werkzeug.exceptions import RequestEntityTooLarge

from choices import CURRENCY_SYMBOLS
from config import Config
from extensions import csrf, db, login_manager
from i18n import get_lang, has_key, load_translations, translate
from security import back, csp_nonce, set_security_headers


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    db.init_app(app)
    with app.app_context():
        upgrade_schema()
    login_manager.init_app(app)
    csrf.init_app(app)
    load_translations()

    from models import User

    @login_manager.user_loader
    def load_user(session_id):
        # session_id is "<user id>:<password stamp>" (see User.get_id), so a
        # password change logs out every other browser, remember-me included.
        user_id, _, stamp = str(session_id).partition(":")
        if not user_id.isdigit():
            return None
        user = db.session.get(User, int(user_id))
        if not user or not user.is_active or stamp != user.session_stamp():
            return None   # disabled account or old password => logged out
        return user

    from routes import admin, auth, products, reports, sellers
    for module in (auth, products, sellers, reports, admin):
        app.register_blueprint(module.bp)

    register_template_helpers(app)
    register_pages(app)
    register_errors(app)
    register_cli(app)
    return app


# Columns added after v1. There is no migration tool yet, so an existing
# database gets them here on start-up (no need to re-seed).
NEW_COLUMNS = {"users": {"avatar": "VARCHAR(64)"}}


def upgrade_schema():
    from sqlalchemy import inspect, text
    import models  # noqa: F401  (registers the tables)
    inspector = inspect(db.engine)
    tables = set(inspector.get_table_names())
    for table, columns in NEW_COLUMNS.items():
        if table not in tables:
            continue          # fresh database: init-db / seed creates everything
        existing = {c["name"] for c in inspector.get_columns(table)}
        for name, sql_type in columns.items():
            if name not in existing:
                with db.engine.begin() as conn:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {sql_type}"))


def register_template_helpers(app):
    @app.context_processor
    def inject():
        lang = get_lang()

        def t(key, **kwargs):
            return translate(key, lang, **kwargs)

        def t_err(key):
            """Form errors are translation keys; anything else gets a generic message."""
            return translate(key, lang) if has_key(key) else translate("err.invalid", lang)

        def url_with(**changes):
            """Current URL with some query args changed (None/'' removes them)."""
            args = request.args.to_dict()
            for k, v in changes.items():
                if v in (None, ""):
                    args.pop(k, None)
                else:
                    args[k] = v
            return url_for(request.endpoint, **(request.view_args or {}), **args)

        def sell_url():
            """Where every "Start selling" button goes: sellers straight to a new
            listing, admins to their panel, visitors to seller sign-up."""
            if current_user.is_authenticated:
                return url_for("admin.index") if current_user.is_admin else url_for("products.new")
            return url_for("auth.register")

        return {
            "t": t, "t_err": t_err, "lang": lang, "sell_url": sell_url,
            "dir": "rtl" if lang == "ar" else "ltr",
            "currency_symbols": CURRENCY_SYMBOLS, "url_with": url_with,
            "csp_nonce": csp_nonce,
        }

    @app.template_filter("date")
    def format_date(value):
        # <bdi dir=ltr> keeps the date readable inside Arabic sentences.
        return Markup(f'<bdi dir="ltr">{value:%Y-%m-%d}</bdi>') if value else ""


def register_pages(app):
    @app.route("/lang/<code>")
    def set_language(code):
        if code in app.config["LANGUAGES"]:
            session["lang"] = code
        return redirect(back("products.index"))

    @app.route("/media/<path:filename>")
    def media(filename):
        response = send_from_directory(app.config["UPLOAD_FOLDER"], filename)
        response.headers["Cache-Control"] = "public, max-age=2592000"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.route("/")
    def landing():
        """Marketing front page, in front of the market itself (/home)."""
        from sqlalchemy import func
        from sqlalchemy.orm import selectinload
        from models import Product, User
        from routes.products import active_categories, public_products
        available = public_products().filter(Product.status == "available")
        showcase = (available.filter(Product.images.any())
                    .options(selectinload(Product.images))
                    .order_by(Product.created_at.desc()).limit(4).all())
        stats = {
            "products": available.count(),
            "sellers": User.query.filter_by(role="seller", is_active=True).count(),
            "cities": available.with_entities(func.count(func.distinct(Product.city))).scalar() or 0,
        }
        return render_template("landing.html", showcase=showcase, stats=stats,
                               categories=active_categories())

    @app.route("/terms")
    def terms():
        return render_template("pages/terms.html")

    @app.route("/safety")
    def safety():
        return render_template("pages/safety.html")

    app.after_request(set_security_headers)


def register_errors(app):
    def page(code):
        return render_template("errors/error.html", code=code), code

    for code in (400, 403, 404, 405, 429, 500):
        app.register_error_handler(code, lambda e, c=code: page(c))

    @app.errorhandler(RequestEntityTooLarge)
    def too_large(e):
        flash("err.image_size", "error")
        return redirect(back("products.index"))

    @app.errorhandler(CSRFError)
    def csrf_error(e):
        flash("err.csrf", "error")
        return redirect(back("products.index"))


def register_cli(app):
    @app.cli.command("init-db")
    def init_db():
        """Create all tables."""
        db.create_all()
        click.echo("Tables created.")

    @app.cli.command("seed")
    @click.option("--reset", is_flag=True, help="Drop everything first.")
    def seed_cmd(reset):
        """Load demo categories, sellers, an admin and products."""
        from seed import run_seed
        run_seed(reset=reset)

    @app.cli.command("create-admin")
    @click.option("--email", prompt=True)
    @click.option("--name", prompt=True, default="Admin")
    @click.password_option()
    def create_admin(email, name, password):
        from models import User
        email = email.strip().lower()
        user = User.query.filter_by(email=email).first() or User(email=email, city="other")
        user.name, user.role, user.is_active = name, "admin", True
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        click.echo(f"Admin ready: {email}")


app = create_app()

if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
