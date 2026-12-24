import click
from flask import Flask, render_template
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import generate_password_hash

from . import permissions
from .config import Config
from .extensions import csrf, db, limiter, login_manager, migrate
from .models import User


def create_app(config=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if config:
        app.config.update(config)
    if not app.config["SECRET_KEY"]:
        raise RuntimeError("SECRET_KEY must be set")
    if app.config["HTTPS"]:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    db.init_app(app)
    migrate.init_app(app, db)
    csrf.init_app(app)
    limiter.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = "auth.login"

    @login_manager.user_loader
    def load_user(user_id):
        user = db.session.get(User, int(user_id))
        return user if user and user.is_active else None

    from .blueprints import admin, auth, importer, main, recipes

    for bp in (auth.bp, main.bp, recipes.bp, admin.bp, importer.bp):
        app.register_blueprint(bp)

    @app.context_processor
    def inject():
        from flask_login import current_user

        ctx = {"APP_VERSION": app.config["VERSION"], "LEVEL": {"READ": 1, "CONTRIBUTE": 2, "FULL": 3}, "level_names": permissions.LEVEL_NAMES}
        if current_user.is_authenticated:
            ctx["tree_my"] = permissions.own_roots(current_user)
            ctx["tree_shared"] = permissions.shared_roots(current_user)
            ctx["tree_shared_recipes"] = permissions.shared_recipes(current_user)
            ctx["tree_by_me_nodes"], ctx["tree_by_me_recipes"] = permissions.shared_by_me(current_user)
            ctx["circle_summary"] = ", ".join(
                f"{c.member.label} ({c.level})" for c in permissions.circle_of(current_user))
            ctx["has_unfiled"] = bool(permissions.unfiled_recipes(current_user))
            ctx["node_level"] = lambda n: permissions.node_level(current_user, n)
        return ctx

    @app.after_request
    def headers(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "same-origin")
        return resp

    @app.errorhandler(403)
    def forbidden(e):
        return render_template("error.html", code=403, message="You don't have access to that."), 403

    @app.errorhandler(404)
    def not_found(e):
        return render_template("error.html", code=404, message="Not found."), 404

    @app.errorhandler(413)
    def too_large(e):
        return render_template("error.html", code=413, message="Upload too large."), 413

    @app.cli.command("bootstrap-admin")
    def bootstrap_admin():
        """Create the first admin from FORKSTACK_ADMIN_EMAIL / FORKSTACK_ADMIN_PASSWORD."""
        email, pw = app.config["ADMIN_EMAIL"], app.config["ADMIN_PASSWORD"]
        if not email or not pw:
            click.echo("No admin env vars set; skipping admin bootstrap.")
            return
        if len(pw) < app.config["MIN_PASSWORD_LENGTH"]:
            raise click.ClickException("FORKSTACK_ADMIN_PASSWORD is too short.")
        if User.query.filter_by(email=email).first():
            click.echo("Admin already exists.")
            return
        db.session.add(User(email=email, password_hash=generate_password_hash(pw),
                            display_name="Admin", role="admin", status="active"))
        db.session.commit()
        click.echo(f"Created admin {email}")

    return app
