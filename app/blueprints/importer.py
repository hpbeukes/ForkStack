import os
import secrets
import tempfile
import time

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from .. import importing as imp
from .. import permissions as perm
from ..extensions import db

bp = Blueprint("importer", __name__)

STORE = os.path.join(tempfile.gettempdir(), "forkstack-import")
KEEP_SECONDS = 2 * 3600


def _path(token):
    if not imp.NAME_RE.match(token or ""):
        return None
    return os.path.join(STORE, f"{current_user.id}-{token}.json")


def _purge_old():
    if not os.path.isdir(STORE):
        return
    cutoff = time.time() - KEEP_SECONDS
    for name in os.listdir(STORE):
        p = os.path.join(STORE, name)
        try:
            if os.path.getmtime(p) < cutoff:
                os.remove(p)
        except OSError:
            pass


def _my_nodes():
    return [(n.id, perm.node_path(n)) for n in perm.move_targets(current_user, current_user.id)]


def _nodes_sorted():
    return sorted(_my_nodes(), key=lambda x: x[1].lower())


@bp.route("/import", methods=["GET", "POST"])
@login_required
def import_upload():
    if request.method == "GET":
        return render_template("import_upload.html", max_recipes=imp.MAX_RECIPES)
    upload = request.files.get("file")
    if not upload or not upload.filename:
        flash("Choose a JSON file.", "error")
        return redirect(url_for("importer.import_upload"))
    raw = upload.read(imp.MAX_FILE_BYTES + 1)
    try:
        recipes = imp.parse_import(raw)
    except imp.ImportFileError as e:
        flash(str(e), "error")
        return redirect(url_for("importer.import_upload"))
    os.makedirs(STORE, exist_ok=True)
    _purge_old()
    token = secrets.token_hex(16)
    with open(_path(token), "wb") as f:
        f.write(raw)
    return _preview(token, recipes)


def _preview(token, recipes, form=None):
    paths = imp.group_paths(recipes)
    warnings = imp.preview_warnings(current_user.id, recipes, paths)
    groups = [
        {"index": g, "path": p, "label": " / ".join(p) or "(no path in file)",
         "items": [(i, r) for i, r in enumerate(recipes) if r["path"] == p]}
        for g, p in enumerate(paths)
    ]
    return render_template("import_preview.html", token=token, groups=groups, warnings=warnings,
                           nodes=_nodes_sorted(), total=len(recipes), form=form or {})


@bp.route("/import/confirm", methods=["POST"])
@login_required
def import_confirm():
    token = request.form.get("token", "")
    path = _path(token)
    if not path or not os.path.exists(path):
        flash("The uploaded file has expired. Please upload it again.", "error")
        return redirect(url_for("importer.import_upload"))
    with open(path, "rb") as f:
        recipes = imp.parse_import(f.read())
    paths = imp.group_paths(recipes)
    try:
        summary = imp.run_import(current_user, recipes, paths, request.form)
        db.session.commit()
    except imp.ImportFileError as e:
        db.session.rollback()
        flash(str(e), "error")
        return _preview(token, recipes, request.form)
    os.remove(path)
    return render_template("import_done.html", s=summary)
