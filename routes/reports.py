import secrets

from flask import Blueprint, abort, current_app, flash, redirect, request, url_for

from extensions import db
from forms import ReportForm
from models import Product
from security import rate_limited
from services import moderation_service

bp = Blueprint("reports", __name__)

TOKEN_COOKIE = "sn_rt"


@bp.route("/product/<int:product_id>/report", methods=["POST"])
@rate_limited("report", 10, 60 * 60)
def report(product_id):
    product = db.get_or_404(Product, product_id)
    if product.status == "hidden":
        abort(404)
    form = ReportForm()
    target = url_for("products.detail", product_id=product.id)
    if not form.validate_on_submit():
        flash("err.reason", "error")
        return redirect(target + "#report")
    # Anonymous reporter: a random browser token, no account needed.
    token = request.cookies.get(TOKEN_COOKIE) or secrets.token_hex(16)
    _, created = moderation_service.create_report(product, token, form.reason.data,
                                                  form.details.data)
    flash("flash.report_sent" if created else "flash.report_duplicate", "success")
    response = redirect(target)
    response.set_cookie(TOKEN_COOKIE, token, max_age=60 * 60 * 24 * 365,
                        httponly=True, samesite="Lax",
                        secure=current_app.config["SESSION_COOKIE_SECURE"])
    return response
