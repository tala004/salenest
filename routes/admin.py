from functools import wraps

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func
from sqlalchemy.orm import joinedload

from choices import REPORT_STATUSES
from extensions import db
from forms import HideProductForm
from models import ContactEvent, Product, Report, User
from services import moderation_service

bp = Blueprint("admin", __name__, url_prefix="/admin")


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapper(*args, **kwargs):
        if not current_user.is_admin:
            abort(403)
        return view(*args, **kwargs)
    return wrapper


@bp.route("/")
@admin_required
def index():
    stats = {
        "sellers": User.query.filter_by(role="seller").count(),
        "products": Product.query.count(),
        "available": Product.query.filter_by(status="available").count(),
        "hidden": Product.query.filter_by(status="hidden").count(),
        "open_reports": Report.query.filter(Report.status.in_(("new", "reviewing"))).count(),
        "contacts": ContactEvent.query.count(),
    }
    recent = (Report.query.options(joinedload(Report.product))
              .filter(Report.status.in_(("new", "reviewing")))
              .order_by(Report.created_at.desc()).limit(5).all())
    return render_template("admin/index.html", stats=stats, recent=recent)


@bp.route("/reports")
@admin_required
def reports():
    status = request.args.get("status", "open")
    query = Report.query.options(joinedload(Report.product).joinedload(Product.seller))
    if status == "open":
        query = query.filter(Report.status.in_(("new", "reviewing")))
    elif status in REPORT_STATUSES:
        query = query.filter(Report.status == status)
    page = request.args.get("page", 1, type=int)
    pagination = (query.order_by(Report.created_at.desc())).paginate(page=page,
                             per_page=20, error_out=False)
    return render_template("admin/reports.html", reports=pagination.items,
                           pagination=pagination, status=status,
                           statuses=REPORT_STATUSES, hide_form=HideProductForm())


@bp.route("/reports/<int:report_id>/status", methods=["POST"])
@admin_required
def report_status(report_id):
    report = db.get_or_404(Report, report_id)
    status = request.form.get("status")
    if status not in REPORT_STATUSES:
        abort(400)
    moderation_service.set_report_status(report, status, current_user)
    flash("flash.report_updated", "success")
    return redirect(request.referrer or url_for("admin.reports"))


@bp.route("/products")
@admin_required
def products():
    status = request.args.get("status", "")
    q = (request.args.get("q") or "").strip()
    query = Product.query.options(joinedload(Product.seller))
    if status in ("available", "sold", "hidden"):
        query = query.filter(Product.status == status)
    if q:
        query = query.filter(Product.title.ilike(f"%{q}%"))
    counts = dict(db.session.query(Report.product_id, func.count(Report.id))
                  .group_by(Report.product_id).all())
    page = request.args.get("page", 1, type=int)
    pagination = (query.order_by(Product.created_at.desc())).paginate(page=page,
                             per_page=20, error_out=False)
    return render_template("admin/products.html", products=pagination.items,
                           pagination=pagination, status=status, q=q,
                           report_counts=counts, hide_form=HideProductForm())


@bp.route("/products/<int:product_id>/hide", methods=["POST"])
@admin_required
def hide_product(product_id):
    product = db.get_or_404(Product, product_id)
    form = HideProductForm()
    if not form.validate_on_submit():
        flash("err.required", "error")
        return redirect(request.referrer or url_for("admin.products"))
    moderation_service.hide_product(product, form.reason.data, form.note.data)
    # Reports on this product that were still open are now handled.
    for report in product.reports:
        if report.status in ("new", "reviewing"):
            moderation_service.set_report_status(report, "handled", current_user)
    flash("flash.product_hidden", "success")
    return redirect(request.referrer or url_for("admin.products"))


@bp.route("/products/<int:product_id>/unhide", methods=["POST"])
@admin_required
def unhide_product(product_id):
    product = db.get_or_404(Product, product_id)
    moderation_service.unhide_product(product)
    flash("flash.product_unhidden", "success")
    return redirect(request.referrer or url_for("admin.products"))


@bp.route("/users")
@admin_required
def users():
    q = (request.args.get("q") or "").strip()
    query = User.query
    if q:
        query = query.filter((User.name.ilike(f"%{q}%")) | (User.email.ilike(f"%{q}%")))
    page = request.args.get("page", 1, type=int)
    pagination = (query.order_by(User.created_at.desc())).paginate(page=page,
                             per_page=20, error_out=False)
    product_counts = dict(db.session.query(Product.user_id, func.count(Product.id))
                          .group_by(Product.user_id).all())
    hidden_counts = dict(db.session.query(Product.user_id, func.count(Product.id))
                         .filter(Product.status == "hidden").group_by(Product.user_id).all())
    return render_template("admin/users.html", users=pagination.items, pagination=pagination,
                           q=q, product_counts=product_counts, hidden_counts=hidden_counts)


@bp.route("/users/<int:user_id>/toggle", methods=["POST"])
@admin_required
def toggle_user(user_id):
    user = db.get_or_404(User, user_id)
    if user.id == current_user.id or user.is_admin:
        abort(400)
    moderation_service.set_user_active(user, not user.is_active)
    flash("flash.user_enabled" if user.is_active else "flash.user_disabled", "success")
    return redirect(request.referrer or url_for("admin.users"))
