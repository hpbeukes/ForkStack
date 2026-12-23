from datetime import datetime, timezone

from flask_login import UserMixin
from sqlalchemy import LargeBinary, UniqueConstraint
from sqlalchemy.dialects.mysql import LONGBLOB

from .extensions import db


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(UserMixin, db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    display_name = db.Column(db.String(100), nullable=False, default="")
    role = db.Column(db.String(10), nullable=False, default="user")  # admin | user
    status = db.Column(db.String(10), nullable=False, default="pending")  # pending | active | disabled
    created_at = db.Column(db.DateTime, nullable=False, default=_now)

    @property
    def is_active(self):
        return self.status == "active"

    @property
    def is_admin(self):
        return self.role == "admin"

    @property
    def label(self):
        return self.display_name or self.email


class Node(db.Model):
    """A folder in the tree. parent_id NULL => a CookBook. owner_id is the tree owner."""

    __tablename__ = "nodes"
    id = db.Column(db.Integer, primary_key=True)
    owner_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    parent_id = db.Column(db.Integer, db.ForeignKey("nodes.id", ondelete="CASCADE"), nullable=True, index=True)
    name = db.Column(db.String(200), nullable=False)
    is_shared = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    created_at = db.Column(db.DateTime, nullable=False, default=_now)

    owner = db.relationship("User")
    parent = db.relationship("Node", remote_side=[id], back_populates="children")
    children = db.relationship(
        "Node", back_populates="parent", cascade="all, delete-orphan",
        order_by="func.lower(Node.name)", passive_deletes=True,
    )
    placements = db.relationship("Placement", back_populates="node", cascade="all, delete-orphan", passive_deletes=True)

    def ancestors(self):
        n, out = self.parent, []
        while n is not None:
            out.append(n)
            n = n.parent
        return list(reversed(out))

    def descendant_ids(self):
        ids, stack = set(), [self]
        while stack:
            cur = stack.pop()
            for c in cur.children:
                ids.add(c.id)
                stack.append(c)
        return ids


class Recipe(db.Model):
    __tablename__ = "recipes"
    id = db.Column(db.Integer, primary_key=True)
    owner_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = db.Column(db.String(200), nullable=False)
    has_image = db.Column(db.Boolean, nullable=False, default=False)
    image_mime = db.Column(db.String(50), nullable=True)
    image_data = db.deferred(db.Column(LargeBinary().with_variant(LONGBLOB, "mysql"), nullable=True))
    is_shared = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    created_at = db.Column(db.DateTime, nullable=False, default=_now)
    updated_at = db.Column(db.DateTime, nullable=False, default=_now, onupdate=_now)

    owner = db.relationship("User")
    sections = db.relationship(
        "RecipeSection", back_populates="recipe", cascade="all, delete-orphan",
        order_by="RecipeSection.sort_order", passive_deletes=True,
    )
    placements = db.relationship("Placement", back_populates="recipe", cascade="all, delete-orphan", passive_deletes=True)
    comments = db.relationship(
        "Comment", back_populates="recipe", cascade="all, delete-orphan",
        order_by="Comment.created_at, Comment.id", passive_deletes=True,
    )


class Comment(db.Model):
    __tablename__ = "comments"
    id = db.Column(db.Integer, primary_key=True)
    recipe_id = db.Column(db.Integer, db.ForeignKey("recipes.id", ondelete="CASCADE"), nullable=False, index=True)
    author_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    body = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=_now)

    recipe = db.relationship("Recipe", back_populates="comments")
    author = db.relationship("User")


class RecipeSection(db.Model):
    """One ingredients+method group. group_name is kept always, hidden in views when empty."""

    __tablename__ = "recipe_sections"
    id = db.Column(db.Integer, primary_key=True)
    recipe_id = db.Column(db.Integer, db.ForeignKey("recipes.id", ondelete="CASCADE"), nullable=False, index=True)
    sort_order = db.Column(db.Integer, nullable=False, default=0)
    group_name = db.Column(db.String(200), nullable=False, default="")
    ingredients = db.Column(db.Text, nullable=False, default="")
    method = db.Column(db.Text, nullable=False, default="")

    recipe = db.relationship("Recipe", back_populates="sections")


class Placement(db.Model):
    """Where a recipe appears in a tree. Extra placements are references, not copies."""

    __tablename__ = "recipe_placements"
    __table_args__ = (UniqueConstraint("recipe_id", "node_id", name="uq_placement_recipe_node"),)
    id = db.Column(db.Integer, primary_key=True)
    recipe_id = db.Column(db.Integer, db.ForeignKey("recipes.id", ondelete="CASCADE"), nullable=False)
    node_id = db.Column(db.Integer, db.ForeignKey("nodes.id", ondelete="CASCADE"), nullable=False, index=True)
    added_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=_now)

    recipe = db.relationship("Recipe", back_populates="placements")
    node = db.relationship("Node", back_populates="placements")
    added_by = db.relationship("User")


class CircleMember(db.Model):
    """Owner's sharing circle: `member` may access everything the owner marks as shared, at `level`."""

    __tablename__ = "circle_members"
    __table_args__ = (UniqueConstraint("owner_id", "member_id", name="uq_circle_owner_member"),)
    id = db.Column(db.Integer, primary_key=True)
    owner_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    member_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    level = db.Column(db.String(12), nullable=False)  # read | contribute
    created_at = db.Column(db.DateTime, nullable=False, default=_now)

    owner = db.relationship("User", foreign_keys=[owner_id])
    member = db.relationship("User", foreign_keys=[member_id])
