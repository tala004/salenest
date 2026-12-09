from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from extensions import db
from forms import LoginForm, RegisterForm
from models import User
from security import allow, safe_next

# Checked against when the email is unknown, so a wrong email takes as long
# as a wrong password (no hint about which emails have accounts).
_DUMMY_HASH = User.make_hash("not-a-real-password")

bp = Blueprint("auth", __name__)


@bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("sellers.dashboard"))
    form = RegisterForm()
    if request.method == "POST" and not allow("register", 5, 60 * 60):
        flash("err.too_many", "error")
        return render_template("auth/register.html", form=form), 429
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        if User.query.filter_by(email=email).first():
            form.email.errors.append("err.email_taken")
        else:
            user = User(name=form.name.data.strip(), email=email, city=form.city.data)
            user.set_password(form.password.data)
            db.session.add(user)
            db.session.commit()
            login_user(user)
            flash("flash.registered", "success")
            return redirect(url_for("sellers.edit_profile"))
    return render_template("auth/register.html", form=form)


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("sellers.dashboard"))
    form = LoginForm()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        # Per visitor, and per account so one address can't be guessed at
        # from many places at once.
        if not (allow("login", 20, 15 * 60) and allow("login-email", 10, 15 * 60, extra=email)):
            flash("err.too_many", "error")
            return render_template("auth/login.html", form=form), 429
        user = User.query.filter_by(email=email).first()
        if user is None:
            User.check_hash(_DUMMY_HASH, form.password.data)
            flash("flash.login_failed", "error")
        elif not user.check_password(form.password.data):
            flash("flash.login_failed", "error")
        elif not user.is_active:
            flash("flash.account_disabled", "error")
        else:
            login_user(user, remember=form.remember.data)
            flash("flash.logged_in", "success")
            default = url_for("admin.index") if user.is_admin else url_for("sellers.dashboard")
            return redirect(safe_next(request.args.get("next")) or default)
    return render_template("auth/login.html", form=form)


@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    flash("flash.logged_out", "success")
    return redirect(url_for("products.index"))
