import io

from PIL import Image, ImageOps, UnidentifiedImageError

from .extensions import db
from .models import Node, Placement, Recipe, RecipeSection

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}


class ImageError(ValueError):
    pass


def process_image(file_storage, max_px, max_mb):
    """Validate an uploaded image and return (jpeg_bytes, mime)."""
    raw = file_storage.read(max_mb * 1024 * 1024 + 1)
    if len(raw) > max_mb * 1024 * 1024:
        raise ImageError(f"Image is larger than {max_mb} MB.")
    try:
        img = Image.open(io.BytesIO(raw))
        if img.format not in ALLOWED_FORMATS:
            raise ImageError("Image must be JPEG, PNG or WebP.")
        img = ImageOps.exif_transpose(img)
        if img.mode in ("RGBA", "LA", "P"):
            img = img.convert("RGBA")
            bg = Image.new("RGB", img.size, "white")
            bg.paste(img, mask=img.split()[-1])
            img = bg
        else:
            img = img.convert("RGB")
        img.thumbnail((max_px, max_px))
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise ImageError("Could not read that image.")
    out = io.BytesIO()
    img.save(out, "JPEG", quality=85, optimize=True)
    return out.getvalue(), "image/jpeg"


def parse_sections(form):
    groups = form.getlist("section_group")
    ings = form.getlist("section_ingredients")
    meths = form.getlist("section_method")
    sections = []
    for i in range(max(len(groups), len(ings), len(meths))):
        g = (groups[i] if i < len(groups) else "").strip()[:200]
        ing = (ings[i] if i < len(ings) else "").strip()
        met = (meths[i] if i < len(meths) else "").strip()
        if g or ing or met:
            sections.append((g, ing, met))
    return sections


def apply_sections(recipe, sections):
    recipe.sections.clear()
    db.session.flush()
    for i, (g, ing, met) in enumerate(sections):
        recipe.sections.append(RecipeSection(sort_order=i, group_name=g, ingredients=ing, method=met))


def delete_node_tree(node):
    """Delete a node, its descendants and their placements.

    Recipes that end up with no placement are deleted if owned by the tree owner,
    otherwise they stay and show up under the owner's "Unfiled".
    """
    ids = node.descendant_ids() | {node.id}
    affected = {
        r[0] for r in db.session.query(Placement.recipe_id).filter(Placement.node_id.in_(ids)).all()
    }
    tree_owner = node.owner_id
    db.session.delete(node)
    db.session.flush()
    for rid in affected:
        recipe = db.session.get(Recipe, rid)
        if recipe and not recipe.placements and recipe.owner_id == tree_owner:
            db.session.delete(recipe)


def create_node(parent, owner_id, name):
    node = Node(owner_id=owner_id, parent_id=parent.id if parent else None, name=name)
    db.session.add(node)
    return node
