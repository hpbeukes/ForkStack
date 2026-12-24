from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from .. import permissions as perm
from ..extensions import db
from ..models import CircleMember, Node, Placement, Recipe, User
from ..services import create_node, delete_node_tree

bp = Blueprint("main", __name__)


def _node_or_404(node_id):
    return db.get_or_404(Node, node_id)


def _require(node, need):
    if not perm.can_node(current_user, node, need):
        abort(404 if perm.node_level(current_user, node) == perm.NONE else 403)


def _clean_name(value):
    name = (value or "").strip()[:200]
    return name or None


@bp.route("/")
@login_required
def home():
    return render_template("home.html")


@bp.route("/node/new", methods=["POST"])
@login_required
def node_new():
    name = _clean_name(request.form.get("name"))
    parent_id = request.form.get("parent_id", type=int)
    if not name:
        flash("Name is required.", "error")
        return redirect(request.referrer or url_for("main.home"))
    if parent_id:
        parent = _node_or_404(parent_id)
        _require(parent, perm.CONTRIBUTE)
        node = create_node(parent, parent.owner_id, name)
    else:
        node = create_node(None, current_user.id, name)
    db.session.commit()
    return redirect(url_for("main.node_view", node_id=node.id))


@bp.route("/node/<int:node_id>")
@login_required
def node_view(node_id):
    node = _node_or_404(node_id)
    _require(node, perm.READ)
    level = perm.node_level(current_user, node)
    placements = sorted(node.placements, key=lambda p: p.recipe.title.lower())
    my_recipes = []
    if level >= perm.CONTRIBUTE:
        here = {p.recipe_id for p in node.placements}
        my_recipes = [r for r in Recipe.query.filter_by(owner_id=current_user.id).order_by(db.func.lower(Recipe.title))
                      if r.id not in here]
    return render_template(
        "node.html", node=node, level=level, placements=placements, my_recipes=my_recipes,
        path=node.ancestors(),
        targets=perm.move_targets(current_user, node.owner_id, {node.id} | node.descendant_ids())
        if level >= perm.CONTRIBUTE else [],
        recipe_targets=sorted(
            ((t.id, perm.node_path(t)) for t in perm.move_targets(current_user, node.owner_id, {node.id})),
            key=lambda x: x[1].lower(),
        ) if level >= perm.CONTRIBUTE else [],
        is_owner=node.owner_id == current_user.id, shared_via=perm.shared_via(node),
        circle_size=len(perm.circle_of(current_user)),
    )


@bp.route("/node/<int:node_id>/rename", methods=["POST"])
@login_required
def node_rename(node_id):
    node = _node_or_404(node_id)
    _require(node, perm.CONTRIBUTE)
    name = _clean_name(request.form.get("name"))
    if name:
        node.name = name
        db.session.commit()
    return redirect(url_for("main.node_view", node_id=node.id))


@bp.route("/node/<int:node_id>/move", methods=["POST"])
@login_required
def node_move(node_id):
    node = _node_or_404(node_id)
    _require(node, perm.CONTRIBUTE)
    target = _node_or_404(request.form.get("target_id", type=int) or 0)
    _require(target, perm.CONTRIBUTE)
    if target.owner_id != node.owner_id:
        flash("Nodes can only be moved within the same tree.", "error")
    elif target.id == node.id or target.id in node.descendant_ids():
        flash("Can't move a node into itself.", "error")
    elif node.parent_id is None and node.owner_id != current_user.id:
        abort(403)
    else:
        node.parent_id = target.id
        db.session.commit()
    return redirect(url_for("main.node_view", node_id=node.id))


@bp.route("/node/<int:node_id>/delete", methods=["POST"])
@login_required
def node_delete(node_id):
    node = _node_or_404(node_id)
    _require(node, perm.FULL)
    parent_id = node.parent_id
    delete_node_tree(node)
    db.session.commit()
    flash("Deleted.", "info")
    return redirect(url_for("main.node_view", node_id=parent_id) if parent_id else url_for("main.home"))


@bp.route("/node/<int:node_id>/place", methods=["POST"])
@login_required
def node_place(node_id):
    """Add a reference to one of the current user's own recipes into this node."""
    node = _node_or_404(node_id)
    _require(node, perm.CONTRIBUTE)
    recipe = db.get_or_404(Recipe, request.form.get("recipe_id", type=int) or 0)
    if recipe.owner_id != current_user.id:
        abort(403)
    if not Placement.query.filter_by(recipe_id=recipe.id, node_id=node.id).first():
        db.session.add(Placement(recipe_id=recipe.id, node_id=node.id, added_by_id=current_user.id))
        db.session.commit()
    return redirect(url_for("main.node_view", node_id=node.id))


@bp.route("/node/<int:node_id>/move-recipes", methods=["POST"])
@login_required
def node_move_recipes(node_id):
    """Bulk-move recipe placements out of this node into another node of the same tree.

    Only the placements move; originals and their other references are untouched.
    """
    node = _node_or_404(node_id)
    _require(node, perm.CONTRIBUTE)
    target = db.get_or_404(Node, request.form.get("target_id", type=int) or 0)
    _require(target, perm.CONTRIBUTE)
    back = redirect(url_for("main.node_view", node_id=node.id))
    if target.owner_id != node.owner_id:
        flash("Recipes can only be moved within the same tree.", "error")
        return back
    if target.id == node.id:
        flash("Choose a different node to move to.", "error")
        return back
    ids = {int(x) for x in request.form.getlist("placement") if x.isdigit()}
    if not ids:
        flash("Tick the recipes you want to move.", "error")
        return back
    already = {p.recipe_id for p in Placement.query.filter_by(node_id=target.id)}
    moved = 0
    for p in Placement.query.filter(Placement.node_id == node.id, Placement.id.in_(ids)):
        if p.recipe_id in already:
            db.session.delete(p)
        else:
            p.node_id = target.id
            already.add(p.recipe_id)
        moved += 1
    db.session.commit()
    flash(f"Moved {moved} recipe{'' if moved == 1 else 's'} to {perm.node_path(target)}.", "info")
    return back


@bp.route("/node/<int:node_id>/sharing", methods=["POST"])
@login_required
def node_sharing(node_id):
    """Owner toggles whether this node (and everything beneath it) is shared with their circle."""
    node = _node_or_404(node_id)
    if node.owner_id != current_user.id:
        abort(403)
    node.is_shared = request.form.get("shared") == "1"
    db.session.commit()
    return redirect(url_for("main.node_view", node_id=node.id))


@bp.route("/people", methods=["GET", "POST"])
@login_required
def circle():
    """Manage the people allowed to see what the user shares, each with one global level."""
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        level = request.form.get("level")
        target = User.query.filter_by(email=email, status="active").first()
        if level not in perm.LEVEL_VALUES:
            flash("Pick a rights level.", "error")
        elif not target:
            flash("No active user with that email.", "error")
        elif target.id == current_user.id:
            flash("That's you.", "error")
        else:
            row = CircleMember.query.filter_by(owner_id=current_user.id, member_id=target.id).first()
            if row:
                row.level = level
            else:
                db.session.add(CircleMember(owner_id=current_user.id, member_id=target.id, level=level))
            db.session.commit()
            flash("Saved.", "info")
        return redirect(url_for("main.circle"))
    members = sorted(perm.circle_of(current_user), key=lambda c: c.member.label.lower())
    return render_template("circle.html", members=members)


@bp.route("/people/<int:member_id>/delete", methods=["POST"])
@login_required
def circle_delete(member_id):
    row = db.get_or_404(CircleMember, member_id)
    if row.owner_id != current_user.id:
        abort(403)
    db.session.delete(row)
    db.session.commit()
    return redirect(url_for("main.circle"))


@bp.route("/shared-by-me")
@login_required
def shared_by_me():
    nodes, recipes = perm.shared_by_me(current_user)
    members = sorted(perm.circle_of(current_user), key=lambda c: c.member.label.lower())
    return render_template("shared_by_me.html", nodes=nodes, recipes=recipes, members=members)


@bp.route("/unfiled")
@login_required
def unfiled():
    return render_template("unfiled.html", recipes=perm.unfiled_recipes(current_user))
