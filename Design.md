# ForkStack – Design

**Status:** implemented (v1). Open questions: none. See §15 for implementation notes.

## 1. Goals
A simple, self-hosted recipe website that runs in Docker, with per-user recipe trees,
sharing between users, and clean printing. Kept deliberately small.

## 2. Technology
| Concern | Choice |
|---|---|
| Language / framework | Python 3 + Flask, server-rendered (Jinja2) pages; small vanilla JS only for the tree |
| Database | MySQL 8 (own container), accessed via SQLAlchemy + PyMySQL |
| Migrations | Alembic (or `create_all` at first start – see open questions) |
| Auth | Email + password, hashed (werkzeug/argon2), Flask-Login session cookies, CSRF protection |
| Production server | gunicorn inside the container |
| Print | Browser print stylesheet **and** server-generated PDF (WeasyPrint) |
| Deployment | docker-compose: `forkstack` (web) + `db` (MySQL) |

Most logic (permissions, tree handling, sharing, validation) lives in Python; JS is only UI sugar.

## 3. Deployment / Docker
- `docker-compose.yml` with two services and a named volume for MySQL data.
- Web port is configurable: `FORKSTACK_PORT` in `.env` (non-standard default, e.g. `8473`),
  mapped `"${FORKSTACK_PORT}:8000"`.
- Configuration via environment variables only (see `Configuration.md`).
- Secrets (`SECRET_KEY`, DB passwords) come from `.env`, never committed.
- Internet exposure later: put a reverse proxy (Caddy/nginx/Traefik) with HTTPS in front;
  app honours `X-Forwarded-*` (ProxyFix) and uses `Secure`/`HttpOnly`/`SameSite` cookies when
  `FORKSTACK_HTTPS=true`. Login rate-limiting is included from the start.

## 4. Users & accounts
- Register with **email + password**. Email is the login ID only; **no emails are sent**.
- **Admin approval required**: new accounts start `pending` and cannot log in until an admin approves.
- Admin page: approve/reject/disable users, reset a user's password (manual, since no email).
- Roles: `admin`, `user`.

## 5. Data model
```
users(id, email UNIQUE, password_hash, display_name, role, status[pending|active|disabled], created_at)

nodes(id, owner_id→users, parent_id→nodes NULL=top-level, name, sort_order, created_at)
    -- A top-level node (parent_id NULL) is a "CookBook".
    -- Nodes form the tree; recipes hang under any node.

recipes(id, owner_id→users, title, image_blob NULL, image_mime NULL,
        created_at, updated_at)

recipe_sections(id, recipe_id→recipes, sort_order,
                group_name  -- kept permanently, may be empty
                ingredients -- free text, one ingredient per line
                method)     -- one free-text block

recipe_placements(id, recipe_id→recipes, node_id→nodes, added_by→users, created_at)

comments(id, recipe_id→recipes ON DELETE CASCADE, author_id→users, body, created_at)
    -- Per recipe, not per placement: everyone who can see the recipe sees the same thread.
    -- Where a recipe appears in a tree. The "original" placement is in the owner's node;
    -- additional placements are REFERENCES (no copy), so edits to the recipe show everywhere.

circle_members(id, owner_id→users, member_id→users, level[read|contribute], UNIQUE(owner_id, member_id))
    -- The owner's global "sharing circle": who may see what the owner marks as shared, at which level.

nodes.is_shared / recipes.is_shared (boolean)
    -- "Shared with my circle" flag. Node flag covers the node and its whole subtree; recipe flag covers
    -- just that recipe (no need to share its node).
```

### Recipe sections
A recipe has one or more sections; each section = optional group name + ingredients (one per line)
+ method (free-text block), e.g. "Sauce", "Cake". The group name column always exists; the heading is
**rendered only when the name is non-empty** (so a simple one-section recipe with no name shows no heading).

### Images
Optional, stored in MySQL as `LONGBLOB`. Uploads are validated (JPEG/PNG/WebP), size-limited
(`FORKSTACK_MAX_IMAGE_MB`), and downscaled server-side (Pillow) to keep the DB small.
Served through an authorised endpoint (`/recipes/<id>/image`), never as a public file.

## 6. Tree view
- Left pane: tree with three roots:
  - **My Cook Books** – the user's own top-level nodes (plus "Unfiled recipes" when any).
  - **Shared** – nodes shared with the user (grouped by sharer) and recipes shared individually with them.
  - **Shared by Me** – the nodes and recipes the user has marked as shared (hover shows the circle); the heading opens a page with the circle and links to "My people".
- Nodes can be created/renamed/moved/deleted; a recipe can be added under any node.
- Deleting a node **cascade-deletes** everything beneath it (child nodes, placements, and the
  recipes owned within, subject to rights) after a confirmation dialog.
- Right pane: recipe view / edit form.

## 7. Sharing & permissions (global circle model)
- Each user keeps one **circle** ("My people" page): other active users, each with **one global level**
  (read-only or contributor). The level is not set per node or recipe.
- The owner marks items as **Shared** with a toggle on the node or recipe page. Everyone in the circle then
  sees them at their global level. A shared **node** includes its whole subtree; a shared **recipe** exposes
  only that recipe (its node stays private).
- Changing a person's level, or removing them, instantly applies to everything shared. Un-ticking an item hides it from everyone.
- Only the **owner** shares, manages the circle, and deletes; members **cannot re-share** or delete.
- Levels:

| Level | View | Add nodes/recipes | Modify | Delete |
|---|---|---|---|---|
| read | ✔ | | | |
| contribute | ✔ | ✔ | ✔ | |
| owner | ✔ | ✔ | ✔ | ✔ |

- Effective right on a node = owner, or the member's level if the node or any ancestor is shared.
- All checks are in one Python module (`permissions.py`) used by every route – no permission logic in templates/JS.

### Comments
Anyone who can view a recipe (including read-only members) can comment; each comment shows the author's
name and time. Authors delete their own comments; the recipe owner can delete any. Comments are not editable,
not printed, and are removed with the recipe. Revoking access hides the thread with the recipe.

### Recipe rights
A user's effective right on a recipe is the best of: owner; the member level if the recipe itself is shared;
or the member level on any shared node it is placed in. Edits by the owner are visible immediately (same original).

### Reference shares of recipes
A user may "assign" one of their own recipes to a node (e.g. in a node shared with the circle).
This creates a `recipe_placements` row – **a reference, not a copy**. Edits to the original
appear everywhere. Circle members with contribute rights on that node may edit the original through the reference.
Only the owner can remove a placement or delete the original (which removes all its placements).

## 8. Printing
- `/recipes/<id>/print` – clean HTML with `@media print` stylesheet (no tree/nav, image, title,
  sections with optional headings, ingredients list, method).
- `/recipes/<id>/pdf` – PDF generated with WeasyPrint from the same template.

## 9. Pages / routes (summary)
`/register`, `/login`, `/logout`, `/` (tree + viewer), `/nodes/*` (CRUD, move), `/recipes/*`
(CRUD, image, print, pdf, place, sharing toggle), `/node/<id>/move-recipes` (bulk move of placements to another node in the same tree), `/import` + `/import/confirm` (JSON import, see Import.md), `/people` (circle), `/shared-by-me`, `/admin/users`.

## 10. Security
Password hashing, CSRF tokens on all POSTs, login rate limiting, authorisation checked server-side on
every request, parameterised queries via ORM, upload validation, secure cookies, no public media.

## 11. Project layout (planned)
```
ForkStack/
  docker-compose.yml  Dockerfile  .env.example
  app/ __init__.py config.py models.py permissions.py
       blueprints/ auth.py main.py recipes.py admin.py
       templates/  static/
  tests/
  Design.md README.md Configuration.md Permissions.md Development.md
```

## 12. Decisions (confirmed)
1. **First admin:** created on first start from `FORKSTACK_ADMIN_EMAIL` / `FORKSTACK_ADMIN_PASSWORD`.
2. **Images:** max upload 5 MB, resized to max 1600 px.
3. **Schema:** Alembic migrations (applied automatically at container start) so updates are safe.
4. **Delete in a shared node:** deleting a recipe from a node removes only that placement (reference), never the original. The original is deleted only by its owner from the owner's own tree (or an explicit "delete recipe everywhere" action by the owner).
5. **Moving:** moving a recipe changes only the placement being moved. Moving it in your own tree leaves its shared references where they are; moving it within a shared tree leaves the original where it is.
6. **Passwords:** minimum 10 characters.
7. **Language/units:** English only; metric by convention; ingredients are free text so imperial can be typed.

## 13. Decisions (round 2, confirmed)
1. **Orphans:** a recipe left with no placement (e.g. a contributor's recipe whose only placement in someone else's shared node was removed) appears in an **"Unfiled"** list under the owner's My Cook Books, where it can be re-placed or deleted. Nothing is lost silently.
2. **Moving nodes:** only within a tree where the user has Contribute rights or higher; a node cannot be moved out of a shared tree into your own (or vice versa across owners).

## 14. Open questions
None at present.

## 15. Implementation notes
- Node delete: removes the subtree and its placements; recipes left with no placement are deleted if owned by the tree owner, otherwise they become "Unfiled" for their owner.
- Node `owner_id` is always the tree owner (nodes a contributor creates belong to the shared tree owner); recipe `owner_id` is the creator.
- Per-request access map `permissions.node_levels(user)` (node id → level) drives every check.
- Non-owners' recipe rights are capped at contribute: only the recipe owner can "Delete everywhere".
- Sharing needs an active target user (looked up by email).
- Admin cannot disable themselves; only pending registrations can be rejected (deleted).
- PDFs embed the image as a data URI (WeasyPrint has no session cookie); the browser print page uses the normal authenticated image URL.
- Images are always re-encoded to JPEG (max 1600 px) which also strips EXIF/metadata.
- Tests: `tests/test_app.py` (SQLite, permissions/sharing/references), `tests/smoke_docker.py` (end-to-end against the running stack).
- Sharing history: v1 had per-node/per-recipe shares with per-user levels (incl. "full"); replaced by the global circle model (migration `0003`; old shares were intentionally dropped, nothing was migrated).
- Because only the owner can delete, contributors can't delete what they add; the owner cleans up. Removing a contributor's recipe from the owner's tree sends it to the contributor's "Unfiled".

## Import
Bulk import of recipes from a JSON file (AI-converted from PDF/Word outside the app; text-based only, no images). Preview groups recipes by suggested path; per group the user picks an existing node and/or a new path; duplicate titles in the destination are auto-renamed (Title (2)) or skipped; all-or-nothing transaction. Limits: 2000 recipes / 10 MB per file; large books are imported per chapter. Details in Import.md.
