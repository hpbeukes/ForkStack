"""JSON recipe import: parsing/validation, destination resolution, creation."""
import json
import re

from .extensions import db
from .models import Node, Placement, Recipe, RecipeSection

FORMAT = "forkstack-import"
MAX_RECIPES = 2000
MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_SECTIONS = 20
MAX_PATH_DEPTH = 10
MAX_TEXT = 50000


class ImportFileError(ValueError):
    pass


def _text(value, where, limit):
    if value is None:
        return ""
    if isinstance(value, list):
        if not all(isinstance(v, str) for v in value):
            raise ImportFileError(f"{where}: must be text or a list of text lines.")
        value = "\n".join(value)
    if not isinstance(value, str):
        raise ImportFileError(f"{where}: must be text.")
    value = value.strip()
    if len(value) > limit:
        raise ImportFileError(f"{where}: too long (max {limit} characters).")
    return value


def parse_path(value, where="path"):
    """Accept a list of names or a 'A / B' string. Returns a tuple of clean names."""
    if value in (None, "", []):
        return ()
    parts = value if isinstance(value, list) else str(value).split("/")
    out = []
    for p in parts:
        if not isinstance(p, str):
            raise ImportFileError(f"{where}: must be a list of names.")
        p = p.strip()
        if p:
            if len(p) > 200:
                raise ImportFileError(f"{where}: a node name is too long (max 200 characters).")
            out.append(p)
    if len(out) > MAX_PATH_DEPTH:
        raise ImportFileError(f"{where}: too deep (max {MAX_PATH_DEPTH} levels).")
    return tuple(out)


def parse_import(raw):
    """Validate an import file (bytes) and return a list of recipe dicts."""
    if len(raw) > MAX_FILE_BYTES:
        raise ImportFileError("File is larger than 10 MB. Split it into several files (e.g. per chapter).")
    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError):
        raise ImportFileError("That is not a valid JSON text file.")
    if isinstance(data, dict):
        if data.get("format") not in (None, FORMAT):
            raise ImportFileError(f'Unknown format "{data.get("format")}" (expected "{FORMAT}").')
        recipes = data.get("recipes")
    else:
        recipes = data
    if not isinstance(recipes, list) or not recipes:
        raise ImportFileError('The file must contain a non-empty "recipes" list.')
    if len(recipes) > MAX_RECIPES:
        raise ImportFileError(f"More than {MAX_RECIPES} recipes in one file. Split it into several files.")
    out = []
    for n, item in enumerate(recipes, 1):
        where = f"Recipe {n}"
        if not isinstance(item, dict):
            raise ImportFileError(f"{where}: must be an object.")
        title = _text(item.get("title"), f"{where} title", 200)
        if not title:
            raise ImportFileError(f"{where}: title is required.")
        where = f'Recipe {n} ("{title[:40]}")'
        sections = item.get("sections")
        if not isinstance(sections, list) or not sections:
            raise ImportFileError(f'{where}: needs a non-empty "sections" list.')
        if len(sections) > MAX_SECTIONS:
            raise ImportFileError(f"{where}: more than {MAX_SECTIONS} sections.")
        clean = []
        for s in sections:
            if not isinstance(s, dict):
                raise ImportFileError(f"{where}: each section must be an object.")
            g = _text(s.get("group"), f"{where} group", 200)
            ing = _text(s.get("ingredients"), f"{where} ingredients", MAX_TEXT)
            met = _text(s.get("method"), f"{where} method", MAX_TEXT)
            if g or ing or met:
                clean.append((g, ing, met))
        if not clean:
            raise ImportFileError(f"{where}: all sections are empty.")
        out.append({"title": title, "path": parse_path(item.get("path"), f"{where} path"), "sections": clean})
    return out


def group_paths(recipes):
    """Distinct suggested paths in order of first appearance. Recipe -> group index via the returned dict."""
    paths = []
    for r in recipes:
        if r["path"] not in paths:
            paths.append(r["path"])
    return paths


def _find_child(user_id, parent_id, name):
    q = Node.query.filter(Node.owner_id == user_id, db.func.lower(Node.name) == name.lower())
    q = q.filter(Node.parent_id.is_(None)) if parent_id is None else q.filter(Node.parent_id == parent_id)
    return q.order_by(Node.id).first()


def resolve_destination(user_id, base, parts, create, cache, created=None):
    """Walk/create `parts` below `base` (None = top level). Returns (node, created_any).

    With create=False a missing part returns (None, True) without touching the database.
    `cache` maps (parent_id, lower name) -> Node so nodes created earlier in the batch are reused.
    """
    node, created_any = base, False
    for name in parts:
        pid = node.id if node else None
        key = (pid, name.lower())
        child = cache.get(key) or _find_child(user_id, pid, name)
        if child is None:
            if not create:
                return None, True
            child = Node(owner_id=user_id, parent_id=pid, name=name)
            db.session.add(child)
            db.session.flush()
            created_any = True
            if created is not None:
                created.append(child)
        cache[key] = child
        node = child
    return node, created_any


def _titles_in(node_id):
    if node_id is None:
        return set()
    rows = (
        db.session.query(Recipe.title)
        .join(Placement, Placement.recipe_id == Recipe.id)
        .filter(Placement.node_id == node_id)
        .all()
    )
    return {t[0].lower() for t in rows}


def unique_title(title, taken):
    if title.lower() not in taken:
        return title
    n = 2
    while True:
        suffix = f" ({n})"
        cand = title[: 200 - len(suffix)] + suffix
        if cand.lower() not in taken:
            return cand
        n += 1


def preview_warnings(user_id, recipes, paths):
    """Duplicate warnings against the default destination (existing nodes matching the suggested path)."""
    warnings = {}
    cache, taken = {}, {}
    for i, r in enumerate(recipes):
        node, _ = resolve_destination(user_id, None, r["path"], False, cache) if r["path"] else (None, True)
        nid = node.id if node else None
        if nid not in taken:
            taken[nid] = _titles_in(nid)
        low = r["title"].lower()
        if low in taken[nid]:
            warnings[i] = "A recipe with this title already exists in the destination" if nid is not None \
                else "Duplicate title in this file"
        taken[nid].add(low)
    return warnings


NAME_RE = re.compile(r"^[0-9a-f]{32}$")


def run_import(user, recipes, paths, form):
    """Create the selected recipes. Returns a summary dict. Caller commits/rolls back.

    form keys: use_<i>, title_<i>, dest_node_<g>, dest_path_<g>, on_duplicate (rename|skip).
    """
    skip_dups = form.get("on_duplicate") == "skip"
    cache, taken, dest_cache = {}, {}, {}
    made = renamed = skipped_dup = skipped_unticked = nodes_created = 0

    for i, r in enumerate(recipes):
        if not form.get(f"use_{i}"):
            skipped_unticked += 1
            continue
        g = paths.index(r["path"])
        if g not in dest_cache:
            base = None
            raw = (form.get(f"dest_node_{g}") or "").strip()
            if raw:
                base = db.session.get(Node, int(raw)) if raw.isdigit() else None
                if base is None or base.owner_id != user.id:
                    raise ImportFileError("Choose a destination node from your own cookbooks.")
            parts = parse_path(form.get(f"dest_path_{g}"), "Destination path")
            if base is None and not parts:
                label = " / ".join(r["path"]) or "recipes without a path"
                raise ImportFileError(f'Choose a destination for "{label}".')
            new_nodes = []
            node, _ = resolve_destination(user.id, base, parts, True, cache, new_nodes)
            nodes_created += len(new_nodes)
            dest_cache[g] = node
        node = dest_cache[g]
        if node.id not in taken:
            taken[node.id] = _titles_in(node.id)

        title = (form.get(f"title_{i}") or "").strip()[:200] or r["title"]
        if title.lower() in taken[node.id]:
            if skip_dups:
                skipped_dup += 1
                continue
            title = unique_title(title, taken[node.id])
            renamed += 1
        taken[node.id].add(title.lower())

        recipe = Recipe(owner_id=user.id, title=title)
        for n, (grp, ing, met) in enumerate(r["sections"]):
            recipe.sections.append(RecipeSection(sort_order=n, group_name=grp, ingredients=ing, method=met))
        db.session.add(recipe)
        db.session.flush()
        db.session.add(Placement(recipe_id=recipe.id, node_id=node.id, added_by_id=user.id))
        made += 1

    return {"created": made, "renamed": renamed, "skipped_duplicates": skipped_dup,
            "skipped_unticked": skipped_unticked, "nodes_created": nodes_created}
