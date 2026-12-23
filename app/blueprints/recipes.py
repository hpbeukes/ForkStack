import base64
import io

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, send_file, url_for
from flask_login import current_user, login_required

from .. import permissions as perm
from ..extensions import db
from ..models import Comment, Node, Placement, Recipe
from ..services import ImageError, apply_sections, parse_sections, process_image

bp = Blueprint("recipes", __name__)


def _recipe(recipe_id, need=perm.READ):
    recipe = db.get_or_404(Recipe, recipe_id)
    if perm.recipe_level(current_user, recipe) < need:
        abort(404 if perm.recipe_level(current_user, recipe) == perm.NONE else 403)
    return recipe


def _handle_form(recipe):
    """Validate and apply the recipe form. Returns True on success."""
    title = request.form.get("title", "").strip()[:200]
    if not title:
        flash("Title is required.", "error")
        return False
    sections = parse_sections(request.form)
    upload = request.files.get("image")
    new_image = None
    if upload and upload.filename:
        try:
            new_image = process_image(upload, current_app.config["IMAGE_MAX_PX"], current_app.config["MAX_IMAGE_MB"])
        except ImageError as e:
            flash(str(e), "error")
            return False
    recipe.title = title
    if new_image:
        recipe.image_data, recipe.image_mime = new_image
        recipe.has_image = True
    elif request.form.get("remove_image"):
        recipe.image_data = recipe.image_mime = None
        recipe.has_image = False
    apply_sections(recipe, sections or [("", "", "")])
    return True


def _form_sections(recipe):
    if request.method == "POST":
        return [{"group_name": g, "ingredients": i, "method": m} for g, i, m in parse_sections(request.form)] or [{}]
    if recipe:
        return [{"group_name": s.group_name, "ingredients": s.ingredients, "method": s.method} for s in recipe.sections]
    return [{}]


@bp.route("/recipe/new", methods=["GET", "POST"])
@login_required
def recipe_new():
    node = db.get_or_404(Node, request.values.get("node", type=int) or 0)
    if not perm.can_node(current_user, node, perm.CONTRIBUTE):
        abort(403)
    if request.method == "POST":
        recipe = Recipe(owner_id=current_user.id, title="")
        db.session.add(recipe)
        if _handle_form(recipe):
            db.session.add(Placement(recipe=recipe, node_id=node.id, added_by_id=current_user.id))
            db.session.commit()
            return redirect(url_for("recipes.recipe_view", recipe_id=recipe.id, node=node.id))
        db.session.rollback()
    return render_template("recipe_form.html", recipe=None, node=node, sections=_form_sections(None))


@bp.route("/recipe/<int:recipe_id>")
@login_required
def recipe_view(recipe_id):
    recipe = _recipe(recipe_id)
    node = None
    placement = None
    nid = request.args.get("node", type=int)
    if nid:
        placement = Placement.query.filter_by(recipe_id=recipe.id, node_id=nid).first()
        node = placement.node if placement else None
    level = perm.recipe_level(current_user, recipe)
    node_lvl = perm.node_level(current_user, node) if node else perm.NONE
    targets = perm.move_targets(current_user, node.owner_id, {node.id}) if node and node_lvl >= perm.CONTRIBUTE else []
    return render_template(
        "recipe.html", recipe=recipe, node=node, placement=placement, can_edit=level >= perm.CONTRIBUTE,
        is_owner=recipe.owner_id == current_user.id, node_lvl=node_lvl, targets=targets,
        locations=[p for p in recipe.placements if perm.node_level(current_user, p.node) >= perm.READ],
    )


@bp.route("/recipe/<int:recipe_id>/comments", methods=["POST"])
@login_required
def comment_add(recipe_id):
    recipe = _recipe(recipe_id)
    body = request.form.get("body", "").strip()[:2000]
    if body:
        db.session.add(Comment(recipe_id=recipe.id, author_id=current_user.id, body=body))
        db.session.commit()
    else:
        flash("Comment cannot be empty.", "error")
    return redirect(url_for("recipes.recipe_view", recipe_id=recipe.id, node=request.form.get("node", type=int)) + "#comments")


@bp.route("/comment/<int:comment_id>/delete", methods=["POST"])
@login_required
def comment_delete(comment_id):
    comment = db.get_or_404(Comment, comment_id)
    recipe = _recipe(comment.recipe_id)
    if comment.author_id != current_user.id and recipe.owner_id != current_user.id:
        abort(403)
    db.session.delete(comment)
    db.session.commit()
    return redirect(url_for("recipes.recipe_view", recipe_id=recipe.id, node=request.form.get("node", type=int)) + "#comments")


@bp.route("/recipe/<int:recipe_id>/edit", methods=["GET", "POST"])
@login_required
def recipe_edit(recipe_id):
    recipe = _recipe(recipe_id, perm.CONTRIBUTE)
    nid = request.values.get("node", type=int)
    if request.method == "POST":
        if _handle_form(recipe):
            db.session.commit()
            return redirect(url_for("recipes.recipe_view", recipe_id=recipe.id, node=nid))
        db.session.rollback()
        recipe = _recipe(recipe_id, perm.CONTRIBUTE)
    return render_template("recipe_form.html", recipe=recipe, node=None, node_id=nid, sections=_form_sections(recipe))


@bp.route("/recipe/<int:recipe_id>/image")
@login_required
def recipe_image(recipe_id):
    recipe = _recipe(recipe_id)
    if not recipe.has_image:
        abort(404)
    resp = send_file(io.BytesIO(recipe.image_data), mimetype=recipe.image_mime or "image/jpeg",
                     max_age=0, etag=False)
    resp.headers["Cache-Control"] = "private, no-cache"
    return resp


def _image_uri(recipe):
    if not recipe.has_image:
        return None
    return f"data:{recipe.image_mime or 'image/jpeg'};base64," + base64.b64encode(recipe.image_data).decode()


@bp.route("/recipe/<int:recipe_id>/print")
@login_required
def recipe_print(recipe_id):
    recipe = _recipe(recipe_id)
    return render_template("recipe_print.html", recipe=recipe, pdf=False, image_uri=None)


@bp.route("/recipe/<int:recipe_id>/pdf")
@login_required
def recipe_pdf(recipe_id):
    recipe = _recipe(recipe_id)
    from weasyprint import HTML

    html = render_template("recipe_print.html", recipe=recipe, pdf=True, image_uri=_image_uri(recipe))
    data = HTML(string=html).write_pdf()
    safe = "".join(c if c.isalnum() or c in " -_" else "_" for c in recipe.title).strip() or "recipe"
    return send_file(io.BytesIO(data), mimetype="application/pdf", as_attachment=True, download_name=f"{safe}.pdf")


@bp.route("/recipe/<int:recipe_id>/sharing", methods=["POST"])
@login_required
def recipe_sharing(recipe_id):
    """Owner toggles whether this single recipe is shared with their circle."""
    recipe = _recipe(recipe_id)
    if recipe.owner_id != current_user.id:
        abort(403)
    recipe.is_shared = request.form.get("shared") == "1"
    db.session.commit()
    return redirect(url_for("recipes.recipe_view", recipe_id=recipe.id, node=request.form.get("node", type=int)))


@bp.route("/recipe/<int:recipe_id>/delete", methods=["POST"])
@login_required
def recipe_delete(recipe_id):
    """Owner-only: removes the recipe and every reference to it."""
    recipe = _recipe(recipe_id)
    if not perm.can_delete_recipe_everywhere(current_user, recipe):
        abort(403)
    db.session.delete(recipe)
    db.session.commit()
    flash("Recipe deleted everywhere.", "info")
    return redirect(url_for("main.home"))


@bp.route("/placement/<int:placement_id>/delete", methods=["POST"])
@login_required
def placement_delete(placement_id):
    """Remove a reference from a node; never deletes the original recipe."""
    p = db.get_or_404(Placement, placement_id)
    if not perm.can_node(current_user, p.node, perm.FULL):
        abort(403)
    node_id = p.node_id
    db.session.delete(p)
    db.session.commit()
    flash("Removed from this node.", "info")
    return redirect(url_for("main.node_view", node_id=node_id))


@bp.route("/placement/<int:placement_id>/move", methods=["POST"])
@login_required
def placement_move(placement_id):
    p = db.get_or_404(Placement, placement_id)
    if not perm.can_node(current_user, p.node, perm.CONTRIBUTE):
        abort(403)
    target = db.get_or_404(Node, request.form.get("target_id", type=int) or 0)
    if not perm.can_node(current_user, target, perm.CONTRIBUTE):
        abort(403)
    if target.owner_id != p.node.owner_id:
        flash("Recipes can only be moved within the same tree.", "error")
        return redirect(url_for("recipes.recipe_view", recipe_id=p.recipe_id, node=p.node_id))
    recipe_id = p.recipe_id
    if Placement.query.filter_by(recipe_id=recipe_id, node_id=target.id).first():
        db.session.delete(p)
    else:
        p.node_id = target.id
    db.session.commit()
    return redirect(url_for("recipes.recipe_view", recipe_id=recipe_id, node=target.id))
