from decimal import Decimal, InvalidOperation

from flask import (Blueprint, abort, current_app, flash, jsonify, redirect,
                   render_template, request, session, url_for)
from flask_login import current_user, login_required
from sqlalchemy import case, or_
from sqlalchemy.orm import joinedload, selectinload

from choices import CITIES, CONDITIONS, CURRENCIES, DELIVERY_OPTIONS
from extensions import db
from forms import ProductForm, ReportForm
from i18n import translate
from models import Category, Image, Product, User, utcnow
from security import back, rate_limited
from services import contact_service, image_service

bp = Blueprint("products", __name__)

SORTS = ("newest", "price_asc", "price_desc")


def active_categories():
    return Category.query.filter_by(is_active=True).order_by(Category.sort_order).all()


def public_products():
    """Products anyone may see: not hidden, seller account active."""
    return (Product.query.join(User, Product.user_id == User.id)
            .filter(Product.status != "hidden", User.is_active.is_(True)))


def _decimal(value):
    try:
        d = Decimal(value)
        return d if d >= 0 else None
    except (InvalidOperation, TypeError, ValueError):
        return None


def read_filters(args):
    """Normalise the query string into a clean dict of filters (shared via URL)."""
    f = {
        "q": (args.get("q") or "").strip()[:100],
        "category": args.get("category") or "",
        "condition": args.get("condition") if args.get("condition") in CONDITIONS else "",
        "city": args.get("city") if args.get("city") in CITIES else "",
        "currency": args.get("currency") if args.get("currency") in CURRENCIES else "",
        "min_price": args.get("min_price") or "",
        "max_price": args.get("max_price") or "",
        "negotiable": args.get("negotiable") if args.get("negotiable") in ("1", "0") else "",
        "delivery": args.get("delivery") if args.get("delivery") in DELIVERY_OPTIONS else "",
        "availability": args.get("availability") if args.get("availability") in ("available", "sold", "all") else "available",
        "sort": args.get("sort") if args.get("sort") in SORTS else "newest",
        "per_page": args.get("per_page", type=int) or current_app.config["DEFAULT_PER_PAGE"],
    }
    if f["per_page"] not in current_app.config["PER_PAGE_OPTIONS"]:
        f["per_page"] = current_app.config["DEFAULT_PER_PAGE"]
    # A price range only makes sense inside one currency (no conversion).
    # Price sorting works without one: each currency is sorted on its own.
    if not f["currency"]:
        f["min_price"] = f["max_price"] = ""
    return f


def filtered_query(f):
    query = public_products().options(selectinload(Product.images),
                                      joinedload(Product.category))
    if f["q"]:
        like = f"%{f['q']}%"
        query = query.filter(or_(Product.title.ilike(like), Product.description.ilike(like)))
    if f["category"]:
        query = query.join(Category).filter(Category.slug == f["category"])
    if f["condition"]:
        query = query.filter(Product.condition == f["condition"])
    if f["city"]:
        query = query.filter(Product.city == f["city"])
    if f["currency"]:
        query = query.filter(Product.currency == f["currency"])
        lo, hi = _decimal(f["min_price"]), _decimal(f["max_price"])
        if lo is not None:
            query = query.filter(Product.price >= lo)
        if hi is not None:
            query = query.filter(Product.price <= hi)
    if f["negotiable"]:
        query = query.filter(Product.is_negotiable.is_(f["negotiable"] == "1"))
    if f["delivery"]:
        query = query.filter(Product.delivery_option == f["delivery"])
    if f["availability"] != "all":
        query = query.filter(Product.status == f["availability"])
    if f["sort"] in ("price_asc", "price_desc"):
        price = Product.price.asc() if f["sort"] == "price_asc" else Product.price.desc()
        # No currency chosen: group by currency (ILS, USD, JOD) and sort inside
        # each group, because prices in different currencies are not comparable.
        currency_order = case({c: i for i, c in enumerate(CURRENCIES)},
                              value=Product.currency, else_=len(CURRENCIES))
        query = query.order_by(currency_order, price, Product.created_at.desc())
    else:
        query = query.order_by(Product.created_at.desc(), Product.id.desc())
    return query


@bp.route("/home")
def index():
    latest = (public_products().filter(Product.status == "available")
              .options(selectinload(Product.images))
              .order_by(Product.created_at.desc()).limit(8).all())
    return render_template("index.html", categories=active_categories(), latest=latest)


@bp.route("/products")
def browse():
    f = read_filters(request.args)
    page = request.args.get("page", 1, type=int)
    pagination = (filtered_query(f)).paginate(page=page, per_page=f["per_page"],
                             error_out=False)
    active = {k: v for k, v in f.items()
              if v and k not in ("availability", "sort", "per_page")}
    return render_template("products/browse.html", products=pagination.items,
                           pagination=pagination, f=f, active_filters=active,
                           categories=active_categories(), cities=CITIES,
                           conditions=CONDITIONS, currencies=CURRENCIES,
                           deliveries=DELIVERY_OPTIONS)


def _visible_or_404(product):
    can_see_hidden = current_user.is_authenticated and (
        current_user.is_admin or current_user.id == product.user_id)
    if (product.status == "hidden" or not product.seller.is_active) and not can_see_hidden:
        abort(404)


def _count_view(product):
    if current_user.is_authenticated and current_user.id == product.user_id:
        return
    seen = session.get("seen", [])
    if product.id in seen:
        return
    product.views += 1
    db.session.commit()
    session["seen"] = (seen + [product.id])[-50:]


def _product_url(product):
    base = current_app.config.get("SITE_URL")
    if base:
        return base.rstrip("/") + url_for("products.detail", product_id=product.id)
    return url_for("products.detail", product_id=product.id, _external=True)


@bp.route("/product/<int:product_id>")
def detail(product_id, revealed=None):
    product = db.get_or_404(Product, product_id)
    _visible_or_404(product)
    if revealed is None:
        _count_view(product)
    seller = product.seller
    return render_template(
        "products/detail.html", product=product, seller=seller,
        contacts=seller.visible_contacts(),
        seller_active_count=seller.active_products_count(),
        report_form=ReportForm(), product_url=_product_url(product),
        revealed=revealed or {},
    )


@bp.route("/product/<int:product_id>/contact/<method>", methods=["POST"])
@rate_limited("contact", 30, 10 * 60)
def contact(product_id, method):
    product = db.get_or_404(Product, product_id)
    _visible_or_404(product)
    if method not in product.seller.visible_contacts():
        abort(404)
    contact_service.log_event(method, product.id)
    if method == "whatsapp":
        message = contact_service.whatsapp_message(product, _product_url(product), translate)
        return redirect(contact_service.whatsapp_url(product.seller.whatsapp, message))
    data = contact_service.reveal(product.seller, method)
    if request.accept_mimetypes.best == "application/json" or request.is_json:
        return jsonify(data)
    return detail(product_id, revealed={method: data})


# ---------- seller: create / edit / sold / delete ----------

def _owned_product(product_id):
    product = db.get_or_404(Product, product_id)
    if product.user_id != current_user.id:
        abort(403)
    return product


def _apply_form(product, form):
    product.title = form.title.data.strip()
    product.description = form.description.data.strip()
    product.category_id = form.category_id.data
    product.condition = form.condition.data
    product.price = form.price.data
    product.currency = form.currency.data
    product.is_negotiable = form.price_type.data == "negotiable"
    product.delivery_option = form.delivery_option.data
    product.city = form.city.data


def _new_uploads(form):
    return [f for f in (form.photos.data or []) if f and f.filename]


def _save_images(product, uploads, start_order):
    """Validate every file first, then save; returns an error key or None."""
    for storage in uploads:
        try:
            image_service.validate_upload(storage)
        except image_service.ImageError as exc:
            return str(exc)
    for i, storage in enumerate(uploads):
        name = image_service.save_upload(storage)
        product.images.append(Image(filename=name, sort_order=start_order + i,
                                    alt_text=product.title[:150]))
    return None


@bp.route("/product/new", methods=["GET", "POST"])
@login_required
def new():
    limit = current_app.config["MAX_ACTIVE_PRODUCTS_PER_SELLER"]
    if current_user.products.filter(Product.status != "sold").count() >= limit:
        flash("flash.product_limit", "error")
        return redirect(url_for("sellers.dashboard"))
    form = ProductForm(active_categories())
    if request.method == "GET":
        form.city.data = current_user.city
    if form.validate_on_submit():
        uploads = _new_uploads(form)
        max_images = current_app.config["MAX_IMAGES_PER_PRODUCT"]
        if not uploads:
            form.photos.errors.append("err.image_required")
        elif len(uploads) > max_images:
            form.photos.errors.append("err.image_count")
        else:
            product = Product(user_id=current_user.id)
            _apply_form(product, form)
            error = _save_images(product, uploads, 0)
            if error:
                form.photos.errors.append(error)
            else:
                db.session.add(product)
                db.session.commit()
                flash("flash.product_created", "success")
                return redirect(url_for("products.detail", product_id=product.id))
    return render_template("products/form.html", form=form, product=None)


@bp.route("/product/<int:product_id>/edit", methods=["GET", "POST"])
@login_required
def edit(product_id):
    product = _owned_product(product_id)
    form = ProductForm(active_categories(), obj=product)
    if request.method == "GET":
        form.price_type.data = "negotiable" if product.is_negotiable else "fixed"
    if form.validate_on_submit():
        max_images = current_app.config["MAX_IMAGES_PER_PRODUCT"]
        to_delete = [img for img in product.images
                     if request.form.get(f"delete_{img.id}")]
        keep = [img for img in product.images if img not in to_delete]
        uploads = _new_uploads(form)
        if len(keep) + len(uploads) > max_images:
            form.photos.errors.append("err.image_count")
        elif len(keep) + len(uploads) == 0:
            form.photos.errors.append("err.image_required")
        else:
            # New order from the number inputs (1 = main image).
            for img in keep:
                img.sort_order = request.form.get(f"order_{img.id}", type=int) or 99
            keep.sort(key=lambda i: (i.sort_order, i.id))
            for i, img in enumerate(keep):
                img.sort_order = i
            _apply_form(product, form)
            error = _save_images(product, uploads, len(keep))
            if error:
                form.photos.errors.append(error)
                db.session.rollback()
            else:
                for img in to_delete:
                    image_service.delete_files(img.filename)
                    product.images.remove(img)
                product.updated_at = utcnow()
                db.session.commit()
                flash("flash.product_updated", "success")
                return redirect(url_for("products.detail", product_id=product.id))
    return render_template("products/form.html", form=form, product=product)


@bp.route("/product/<int:product_id>/sold", methods=["POST"])
@login_required
def mark_sold(product_id):
    product = _owned_product(product_id)
    if product.status == "hidden":
        abort(403)
    if product.status == "sold":
        product.status, product.sold_at = "available", None
        flash("flash.product_available", "success")
    else:
        product.status, product.sold_at = "sold", utcnow()
        flash("flash.product_sold", "success")
    db.session.commit()
    return redirect(back("sellers.dashboard"))


@bp.route("/product/<int:product_id>/delete", methods=["POST"])
@login_required
def delete(product_id):
    product = _owned_product(product_id)
    for img in product.images:
        image_service.delete_files(img.filename)
    db.session.delete(product)
    db.session.commit()
    flash("flash.product_deleted", "success")
    return redirect(url_for("sellers.dashboard"))
