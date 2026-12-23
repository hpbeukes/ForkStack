import pytest
from sqlalchemy import event
from sqlalchemy.engine import Engine
from werkzeug.security import generate_password_hash

from app import create_app
from app.extensions import db
from app.models import User


@event.listens_for(Engine, "connect")
def _fk_on(dbapi_conn, _):
    try:
        dbapi_conn.execute("PRAGMA foreign_keys=ON")
    except Exception:
        pass


@pytest.fixture
def app():
    app = create_app({
        "SECRET_KEY": "test", "SQLALCHEMY_DATABASE_URI": "sqlite://", "WTF_CSRF_ENABLED": False,
        "SQLALCHEMY_ENGINE_OPTIONS": {"poolclass": __import__("sqlalchemy.pool", fromlist=["StaticPool"]).StaticPool,
                                      "connect_args": {"check_same_thread": False}},
        "RATELIMIT_ENABLED": False,
    })
    with app.app_context():
        db.create_all()
        for email, role in (("admin@x.com", "admin"), ("a@x.com", "user"), ("b@x.com", "user")):
            db.session.add(User(email=email, role=role, status="active", display_name=email.split("@")[0],
                                password_hash=generate_password_hash("password12345")))
        db.session.commit()
    yield app


def login(app, email):
    c = app.test_client()
    r = c.post("/login", data={"email": email, "password": "password12345"})
    assert r.status_code == 302
    return c
