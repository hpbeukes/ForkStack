"""All access-control rules live here. Routes must use these helpers.

Model: an owner keeps a "circle" of users, each with one global level (read | contribute).
Items the owner marks as shared (nodes: whole subtree; recipes: just that recipe) become
accessible to every circle member at that member's level. Only owners have FULL rights.
"""
from flask import g

from .extensions import db
from .models import CircleMember, Node, Recipe

NONE, READ, CONTRIBUTE, FULL = 0, 1, 2, 3
LEVEL_VALUES = {"read": READ, "contribute": CONTRIBUTE}
LEVEL_NAMES = {READ: "read", CONTRIBUTE: "contribute", FULL: "owner"}


def memberships(user):
    """Map owner_id -> level for every circle the user belongs to. Cached per request."""
    cache = g.setdefault("_memberships", {})
    if user.id not in cache:
        rows = db.session.query(CircleMember).filter(CircleMember.member_id == user.id).all()
        cache[user.id] = {r.owner_id: LEVEL_VALUES[r.level] for r in rows}
    return cache[user.id]


def node_levels(user):
    """Map node_id -> level for every node the user can access (own tree = FULL)."""
    cache = g.setdefault("_node_levels", {})
    if user.id in cache:
        return cache[user.id]

    levels = {}
    member_of = memberships(user)
    owner_ids = set(member_of) | {user.id}
    nodes = db.session.query(Node.id, Node.parent_id, Node.owner_id, Node.is_shared).filter(
        Node.owner_id.in_(owner_ids)).all()
    children = {}
    for nid, pid, oid, shared in nodes:
        children.setdefault(pid, []).append(nid)
        if oid == user.id:
            levels[nid] = FULL
    for nid, pid, oid, shared in nodes:
        if shared and oid in member_of:
            stack = [nid]
            while stack:
                cur = stack.pop()
                levels[cur] = max(levels.get(cur, NONE), member_of[oid])
                stack.extend(children.get(cur, []))
    cache[user.id] = levels
    return levels


def node_level(user, node):
    return node_levels(user).get(node.id, NONE)


def can_node(user, node, need):
    return node_level(user, node) >= need


def recipe_level(user, recipe):
    """Owner => FULL. Others: best of 'recipe itself is shared' and rights on any node holding it."""
    if recipe.owner_id == user.id:
        return FULL
    levels = node_levels(user)
    best = NONE
    for p in recipe.placements:
        best = max(best, levels.get(p.node_id, NONE))
    if recipe.is_shared:
        best = max(best, memberships(user).get(recipe.owner_id, NONE))
    return best


def can_view_recipe(user, recipe):
    return recipe_level(user, recipe) >= READ


def can_edit_recipe(user, recipe):
    return recipe_level(user, recipe) >= CONTRIBUTE


def can_delete_recipe_everywhere(user, recipe):
    return recipe.owner_id == user.id


def shared_roots(user):
    """Nodes shared with the user whose parent is not itself visible to them."""
    levels = node_levels(user)
    ids = [nid for nid, lvl in levels.items() if lvl < FULL]
    if not ids:
        return []
    out = [n for n in db.session.query(Node).filter(Node.id.in_(ids)) if n.parent_id not in levels]
    out.sort(key=lambda n: (n.owner.label.lower(), n.name.lower()))
    return out


def shared_recipes(user):
    """Recipes shared with the user directly (not already reachable through a shared node)."""
    member_of = memberships(user)
    if not member_of:
        return []
    levels = node_levels(user)
    rows = db.session.query(Recipe).filter(Recipe.owner_id.in_(member_of), Recipe.is_shared.is_(True)).all()
    rows = [r for r in rows if not any(p.node_id in levels for p in r.placements)]
    rows.sort(key=lambda r: (r.owner.label.lower(), r.title.lower()))
    return rows


def circle_of(user):
    return db.session.query(CircleMember).filter(CircleMember.owner_id == user.id).all()


def shared_by_me(user):
    """(nodes, recipes) the user marked as shared."""
    nodes = db.session.query(Node).filter(Node.owner_id == user.id, Node.is_shared.is_(True)).order_by(
        db.func.lower(Node.name)).all()
    recipes = db.session.query(Recipe).filter(Recipe.owner_id == user.id, Recipe.is_shared.is_(True)).order_by(
        db.func.lower(Recipe.title)).all()
    return nodes, recipes


def shared_via(node):
    """The nearest shared ancestor (or self) of a node, or None."""
    for n in [node] + node.ancestors()[::-1]:
        if n.is_shared:
            return n
    return None


def own_roots(user):
    return (
        db.session.query(Node)
        .filter(Node.owner_id == user.id, Node.parent_id.is_(None))
        .order_by(db.func.lower(Node.name))
        .all()
    )


def move_targets(user, tree_owner_id, exclude_ids=()):
    """Nodes in the same owner's tree where the user has contribute rights or higher."""
    levels = node_levels(user)
    nodes = db.session.query(Node).filter(Node.owner_id == tree_owner_id).order_by(db.func.lower(Node.name)).all()
    return [n for n in nodes if levels.get(n.id, NONE) >= CONTRIBUTE and n.id not in exclude_ids]


def unfiled_recipes(user):
    return (
        db.session.query(Recipe)
        .filter(Recipe.owner_id == user.id, ~Recipe.placements.any())
        .order_by(db.func.lower(Recipe.title))
        .all()
    )


def node_path(node):
    return " / ".join([a.name for a in node.ancestors()] + [node.name])
