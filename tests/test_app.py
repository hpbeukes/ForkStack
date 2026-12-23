from app.extensions import db
from app.models import CircleMember, Node, Placement, Recipe, User

from conftest import login


def _post_node(c, name, parent=None):
    data = {"name": name}
    if parent:
        data["parent_id"] = parent
    r = c.post("/node/new", data=data)
    assert r.status_code == 302
    return int(r.headers["Location"].rsplit("/", 1)[1])


def _new_recipe(c, node_id, title="Cake"):
    r = c.post(f"/recipe/new?node={node_id}", data={
        "title": title, "node": node_id,
        "section_group": ["Cake", "Sauce"], "section_ingredients": ["flour", "cream"],
        "section_method": ["bake", "whisk"]})
    assert r.status_code == 302, r.data
    return int(r.headers["Location"].split("/recipe/")[1].split("?")[0])


def _circle(c, email, level):
    assert c.post("/people", data={"email": email, "level": level}).status_code == 302


def _share_node(c, nid, on=True):
    assert c.post(f"/node/{nid}/sharing", data={"shared": "1" if on else "0"}).status_code == 302


def _share_recipe(c, rid, on=True):
    assert c.post(f"/recipe/{rid}/sharing", data={"shared": "1" if on else "0"}).status_code == 302


def test_registration_requires_approval(app):
    c = app.test_client()
    r = c.post("/register", data={"email": "n@x.com", "password": "password12345", "password2": "password12345"})
    assert r.status_code == 302
    r = c.post("/login", data={"email": "n@x.com", "password": "password12345"})
    assert r.status_code == 200 and b"waiting for admin approval" in r.data
    admin = login(app, "admin@x.com")
    with app.app_context():
        uid = User.query.filter_by(email="n@x.com").one().id
    admin.post(f"/admin/users/{uid}/approve")
    assert c.post("/login", data={"email": "n@x.com", "password": "password12345"}).status_code == 302


def test_short_password_rejected(app):
    r = app.test_client().post("/register", data={"email": "n@x.com", "password": "short", "password2": "short"})
    assert r.status_code == 200
    with app.app_context():
        assert not User.query.filter_by(email="n@x.com").first()


def test_private_by_default_even_for_circle_members(app):
    a, b = login(app, "a@x.com"), login(app, "b@x.com")
    nid = _post_node(a, "Mine")
    rid = _new_recipe(a, nid)
    _circle(a, "b@x.com", "contribute")  # in the circle, but nothing marked shared
    assert b.get(f"/node/{nid}").status_code == 404
    assert b.get(f"/recipe/{rid}").status_code == 404
    assert b.get(f"/recipe/{rid}/image").status_code == 404
    assert b.get(f"/recipe/{rid}/print").status_code == 404


def test_not_in_circle_sees_nothing_even_if_shared(app):
    a, b = login(app, "a@x.com"), login(app, "b@x.com")
    nid = _post_node(a, "Mine")
    rid = _new_recipe(a, nid)
    _share_node(a, nid)
    assert b.get(f"/node/{nid}").status_code == 404
    assert b.get(f"/recipe/{rid}").status_code == 404


def test_global_level_applies_to_shared_subtree(app):
    a, b = login(app, "a@x.com"), login(app, "b@x.com")
    root = _post_node(a, "Root")
    child = _post_node(a, "Child", root)
    rid = _new_recipe(a, child)
    _circle(a, "b@x.com", "read")
    _share_node(a, root)
    assert b.get(f"/node/{child}").status_code == 200
    assert b.get(f"/recipe/{rid}").status_code == 200
    assert b.post("/node/new", data={"name": "x", "parent_id": child}).status_code == 403
    assert b.post(f"/recipe/{rid}/edit", data={"title": "Hack"}).status_code == 403

    _circle(a, "b@x.com", "contribute")  # one global change updates all shared items
    assert b.post(f"/recipe/{rid}/edit", data={"title": "Better", "section_ingredients": "x"}).status_code == 302
    with app.app_context():
        assert db.session.get(Recipe, rid).title == "Better"
    assert b.post("/node/new", data={"name": "ok", "parent_id": child}).status_code == 302
    assert b.post(f"/node/{child}/delete").status_code == 403  # only owner deletes
    assert b.post(f"/recipe/{rid}/delete").status_code == 403
    with app.app_context():
        pid = Placement.query.filter_by(recipe_id=rid).one().id
    assert b.post(f"/placement/{pid}/delete").status_code == 403

    _share_node(a, root, on=False)
    assert b.get(f"/node/{child}").status_code == 404


def test_share_single_recipe_without_node(app):
    a, b = login(app, "a@x.com"), login(app, "b@x.com")
    n = _post_node(a, "N")
    shared = _new_recipe(a, n, "Shared one")
    other = _new_recipe(a, n, "Private one")
    _circle(a, "b@x.com", "read")
    _share_recipe(a, shared)
    assert b.get(f"/recipe/{shared}").status_code == 200
    assert b.get(f"/recipe/{other}").status_code == 404
    assert b.get(f"/node/{n}").status_code == 404
    home = b.get("/").data
    assert b"Shared one" in home and b"Private one" not in home
    assert b.get(f"/recipe/{shared}/edit").status_code == 403

    _circle(a, "b@x.com", "contribute")
    assert b.post(f"/recipe/{shared}/edit", data={"title": "B edit", "section_ingredients": "x"}).status_code == 302
    assert b.post(f"/recipe/{shared}/sharing", data={"shared": "0"}).status_code == 403

    page = a.get("/shared-by-me").data.split(b"<main>")[1]
    assert b"B edit" in page and b"Private one" not in page
    assert b"Shared by Me" in a.get("/").data

    _share_recipe(a, shared, on=False)
    assert b.get(f"/recipe/{shared}").status_code == 404


def test_comments_show_author_and_delete_rules(app):
    a, b = login(app, "a@x.com"), login(app, "b@x.com")
    n = _post_node(a, "N")
    rid = _new_recipe(a, n, "Cake")
    assert b.post(f"/recipe/{rid}/comments", data={"body": "hi"}).status_code == 404
    _circle(a, "b@x.com", "read")
    _share_recipe(a, rid)
    assert b.post(f"/recipe/{rid}/comments", data={"body": "Lovely from B"}).status_code == 302
    a.post(f"/recipe/{rid}/comments", data={"body": "Thanks from A"})
    page = a.get(f"/recipe/{rid}").data
    assert b"Lovely from B" in page and b"Thanks from A" in page and b"<strong>b</strong>" in page
    with app.app_context():
        from app.models import Comment
        ids = {c.author.email: c.id for c in Comment.query.all()}
    assert a.post(f"/comment/{ids['a@x.com']}/delete").status_code == 302
    assert b.post(f"/comment/{ids['b@x.com']}/delete").status_code == 302
    _share_recipe(a, rid, on=False)
    assert b.post(f"/comment/{ids['b@x.com']}/delete").status_code == 404


def test_remove_from_circle_revokes_everything(app):
    a, b = login(app, "a@x.com"), login(app, "b@x.com")
    n = _post_node(a, "N")
    rid = _new_recipe(a, n)
    _circle(a, "b@x.com", "read")
    _share_node(a, n)
    assert b.get(f"/node/{n}").status_code == 200
    with app.app_context():
        mid = CircleMember.query.one().id
    assert b.post(f"/people/{mid}/delete").status_code == 403
    a.post(f"/people/{mid}/delete")
    assert b.get(f"/node/{n}").status_code == 404
    assert b.get(f"/recipe/{rid}").status_code == 404


def test_only_owner_toggles_sharing_and_circle_needs_active_user(app):
    a, b = login(app, "a@x.com"), login(app, "b@x.com")
    root = _post_node(a, "Root")
    _circle(a, "b@x.com", "contribute")
    _share_node(a, root)
    assert b.post(f"/node/{root}/sharing", data={"shared": "0"}).status_code == 403
    a.post("/people", data={"email": "nobody@x.com", "level": "read"})
    a.post("/people", data={"email": "a@x.com", "level": "read"})
    a.post("/people", data={"email": "b@x.com", "level": "full"})
    with app.app_context():
        assert CircleMember.query.count() == 1
        assert CircleMember.query.one().level == "contribute"


def test_reference_reflects_edits_and_move_keeps_original(app):
    a, b = login(app, "a@x.com"), login(app, "b@x.com")
    mine = _post_node(a, "Mine")
    other = _post_node(a, "Other")
    shared = _post_node(a, "Shared")
    rid = _new_recipe(a, mine)
    _circle(a, "b@x.com", "read")
    _share_node(a, shared)
    assert b.get(f"/recipe/{rid}").status_code == 404
    a.post(f"/node/{shared}/place", data={"recipe_id": rid})
    assert b"Cake" in b.get(f"/recipe/{rid}?node={shared}").data
    a.post(f"/recipe/{rid}/edit", data={"title": "Renamed", "section_ingredients": "z"})
    assert b"Renamed" in b.get(f"/recipe/{rid}?node={shared}").data

    with app.app_context():
        own_id = Placement.query.filter_by(recipe_id=rid, node_id=mine).one().id
    a.post(f"/placement/{own_id}/move", data={"target_id": other})
    with app.app_context():
        assert {p.node_id for p in db.session.get(Recipe, rid).placements} == {other, shared}


def test_cannot_move_across_trees(app):
    a, b = login(app, "a@x.com"), login(app, "b@x.com")
    mine = _post_node(a, "Mine")
    theirs = _post_node(b, "Theirs")
    _circle(b, "a@x.com", "contribute")
    _share_node(b, theirs)
    rid = _new_recipe(a, mine)
    with app.app_context():
        pid = Placement.query.filter_by(recipe_id=rid).one().id
    a.post(f"/placement/{pid}/move", data={"target_id": theirs})
    with app.app_context():
        assert db.session.get(Placement, pid).node_id == mine


def test_delete_node_cascades_and_unfiles_foreign_recipes(app):
    a, b = login(app, "a@x.com"), login(app, "b@x.com")
    root = _post_node(a, "Root")
    sub = _post_node(a, "Sub", root)
    own = _new_recipe(a, sub, "Own")
    _circle(a, "b@x.com", "contribute")
    _share_node(a, root)
    foreign = _new_recipe(b, sub, "Foreign")
    assert a.post(f"/node/{root}/delete").status_code == 302
    with app.app_context():
        assert Node.query.count() == 0
        assert db.session.get(Recipe, own) is None
        assert db.session.get(Recipe, foreign) is not None
    assert b"Foreign" in b.get("/unfiled").data


def test_cannot_place_someone_elses_recipe(app):
    a, b = login(app, "a@x.com"), login(app, "b@x.com")
    n = _post_node(a, "N")
    rid = _new_recipe(a, n)
    m = _post_node(b, "M")
    assert b.post(f"/node/{m}/place", data={"recipe_id": rid}).status_code == 403
    with app.app_context():
        assert not Placement.query.filter_by(recipe_id=rid, node_id=m).first()


def test_group_name_hidden_when_empty(app):
    a = login(app, "a@x.com")
    n = _post_node(a, "N")
    r = a.post(f"/recipe/new?node={n}", data={"title": "Plain", "section_group": [""],
                                               "section_ingredients": ["egg"], "section_method": ["boil"]})
    html = a.get(r.headers["Location"]).data
    assert b'class="group"' not in html and b"egg" in html


def test_admin_only(app):
    a = login(app, "a@x.com")
    assert a.get("/admin/users").status_code == 403
    assert login(app, "admin@x.com").get("/admin/users").status_code == 200
