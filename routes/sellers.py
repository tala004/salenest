from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func
from sqlalchemy.orm import selectinload

from extensions import db
from forms import ProfileForm
from models import ContactEvent, Product, User
from services import contact_service

bp = Blueprint("sellers", __name__)


def _public_seller_or_404(user_id):
    seller = db.get_or_404(User, user_id)
    if not seller.is_active or seller.role != "seller":
        abort(404)
    return seller


@bp.route("/seller/<int:user_id>")
def profile(user_id):
    seller = _public_seller_or_404(user_id)
    products = (seller.products.filter_by(status="available")
                .options(selectinload(Product.images))
                .order_by(Product.created_at.desc()).all())
    return render_template("sellers/profile.html", seller=seller, products=products,
                           contacts=seller.visible_contacts(), revealed={})


@bp.route("/seller/<int:user_id>/contact/<method>", methods=["POST"])
def contact(user_id, method):
    seller = _public_seller_or_404(user_id)
    data = contact_service.reveal(seller, method)
    if data is None:
        abort(404)
    contact_service.log_event(method, None)
    if method == "whatsapp":
        return redirect(data["href"])
    if request.accept_mimetypes.best == "application/json" or request.is_json:
        return jsonify(data)
    products = seller.products.filter_by(status="available").order_by(Product.created_at.desc()).all()
    return render_template("sellers/profile.html", seller=seller, products=products,
                           contacts=seller.visible_contacts(), revealed={method: data})


@bp.route("/dashboard")
@login_required
def dashboard():
    if current_user.is_admin:
        return redirect(url_for("admin.index"))
    products = (current_user.products.options(selectinload(Product.images))
                .order_by(Product.created_at.desc()).all())
    ids = [p.id for p in products]
    contacts = dict(
        db.session.query(ContactEvent.product_id, func.count(ContactEvent.id))
        .filter(ContactEvent.product_id.in_(ids)).group_by(ContactEvent.product_id).all()
    ) if ids else {}
    counts = {s: sum(1 for p in products if p.status == s) for s in ("available", "sold", "hidden")}
    profile_incomplete = not (current_user.bio and current_user.visible_contacts())
    return render_template("sellers/dashboard.html", products=products, contacts=contacts,
                           counts=counts, profile_incomplete=profile_incomplete)


@bp.route("/profile/edit", methods=["GET", "POST"])
@login_required
def edit_profile():
    form = ProfileForm(obj=current_user)
    if form.validate_on_submit():
        for field in ("name", "city", "bio", "phone", "whatsapp", "contact_email", "social_link"):
            value = getattr(form, field).data
            setattr(current_user, field, (value or "").strip())
        for field in ("show_phone", "show_whatsapp", "show_email", "show_social"):
            setattr(current_user, field, bool(getattr(form, field).data))
        db.session.commit()
        flash("flash.profile_saved", "success")
        return redirect(url_for("sellers.dashboard"))
    return render_template("sellers/edit_profile.html", form=form)
