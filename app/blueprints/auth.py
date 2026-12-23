import re
from urllib.parse import urlparse

from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_user, logout_user
from werkzeug.security import check_password_hash, generate_password_hash

from ..extensions import db, limiter
from ..models import User

bp = Blueprint("auth", __name__)
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_DUMMY_HASH = generate_password_hash("not-a-real-password")


def _safe_next(target):
    if target and not urlparse(target).netloc and target.startswith("/") and not target.startswith("//"):
        return target
    return url_for("main.home")


@bp.route("/login", methods=["GET", "POST"])
@limiter.limit(lambda: current_app.config["LOGIN_RATE_LIMIT"], methods=["POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.home"))
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = User.query.filter_by(email=email).first()
        ok = check_password_hash(user.password_hash if user else _DUMMY_HASH, password)
        if user and ok:
            if user.status == "pending":
                flash("Your account is waiting for admin approval.", "error")
            elif user.status == "disabled":
                flash("This account is disabled.", "error")
            else:
                login_user(user)
                return redirect(_safe_next(request.args.get("next")))
        else:
            flash("Invalid email or password.", "error")
    return render_template("login.html")


@bp.route("/register", methods=["GET", "POST"])
@limiter.limit("10 per hour", methods=["POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("main.home"))
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        name = request.form.get("display_name", "").strip()[:100]
        pw = request.form.get("password", "")
        pw2 = request.form.get("password2", "")
        min_len = current_app.config["MIN_PASSWORD_LENGTH"]
        error = None
        if not EMAIL_RE.match(email) or len(email) > 255:
            error = "Enter a valid email address."
        elif len(pw) < min_len:
            error = f"Password must be at least {min_len} characters."
        elif pw != pw2:
            error = "Passwords do not match."
        elif User.query.filter_by(email=email).first():
            error = "That email is already registered."
        if error:
            flash(error, "error")
        else:
            db.session.add(User(email=email, display_name=name,
                                password_hash=generate_password_hash(pw), status="pending"))
            db.session.commit()
            flash("Registered. An admin must approve your account before you can log in.", "info")
            return redirect(url_for("auth.login"))
    return render_template("register.html")


@bp.route("/logout", methods=["POST"])
def logout():
    logout_user()
    return redirect(url_for("auth.login"))
