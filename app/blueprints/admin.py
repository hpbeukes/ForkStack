from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from werkzeug.security import generate_password_hash

from ..extensions import db
from ..models import User

bp = Blueprint("admin", __name__, url_prefix="/admin")


@bp.before_request
@login_required
def require_admin():
    if not current_user.is_admin:
        abort(403)


@bp.route("/users")
def users():
    all_users = User.query.order_by(User.status.desc(), User.email).all()
    return render_template("admin_users.html", users=all_users)


@bp.route("/users/<int:user_id>/<action>", methods=["POST"])
def user_action(user_id, action):
    user = db.get_or_404(User, user_id)
    if user.id == current_user.id and action in ("disable", "reject"):
        flash("You can't do that to your own account.", "error")
        return redirect(url_for("admin.users"))
    if action in ("approve", "enable"):
        user.status = "active"
    elif action == "disable":
        user.status = "disabled"
    elif action == "reject":
        if user.status != "pending":
            flash("Only pending registrations can be rejected; disable active users instead.", "error")
            return redirect(url_for("admin.users"))
        db.session.delete(user)
    elif action == "password":
        pw = request.form.get("password", "")
        if len(pw) < 10:
            flash("Password must be at least 10 characters.", "error")
            return redirect(url_for("admin.users"))
        user.password_hash = generate_password_hash(pw)
    else:
        abort(404)
    db.session.commit()
    flash("Done.", "info")
    return redirect(url_for("admin.users"))
