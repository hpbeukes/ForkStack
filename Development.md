# Development notes

## Local setup and tests
```
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
set SECRET_KEY=x
.venv\Scripts\python -m pytest -q tests        # SQLite, no Docker needed (PDF is not exercised)
.venv\Scripts\python tests\smoke_docker.py http://localhost:8473   # against running stack, uses default .env.example admin
```

## Database migrations (Alembic via Flask-Migrate)
After changing `app/models.py`:
```
set FLASK_APP=wsgi.py
set DATABASE_URL=sqlite:///tmp_mig.db   (or point at a MySQL with the previous schema)
flask db migrate -m "describe change"
```
Review the generated file in `migrations/versions/`, then commit it. The container runs
`flask db upgrade` on every start. Note the `image_data` column uses a MySQL `LONGBLOB` variant.

## Layout
- `app/models.py` tables · `app/permissions.py` ALL access rules · `app/services.py` image/section/node-delete logic
- `app/blueprints/` auth, main (nodes, shares), recipes, admin · `app/templates/`, `app/static/`
- `entrypoint.sh` migrate → bootstrap admin → gunicorn

## Principles
- Keep it simple; logic in Python, minimal JS.
- Permission checks only via `permissions.py`.
- Don't assume requirements – record questions in Design.md §12.

## Decision log
| Decision | Answer |
|---|---|
| Framework | Flask, server-rendered |
| DB | MySQL in docker-compose container |
| Rights | circle member: read or contribute (global); owner only: delete |
| Share scope | owner's circle + "Shared" toggle on a node (subtree) or a single recipe |
| Recipe reference | edits original through reference if rights allow |
| Registration | admin approval; email is login ID only, no email sent |
| Ingredients / method | free text (ingredients per line; method one block) per section |
| Images | stored in MySQL |
| Print | browser print stylesheet + PDF |
| Node delete | cascade with confirmation |
| Schema | Alembic migrations, run at container start |
| First admin | env vars on first start |
| Images | 5 MB limit, resized to 1600 px |
| Recipe delete in shared node | removes only the reference |
| Recipe move | moves only that placement; other placements/original unaffected |
| Passwords | min 10 chars |
| Orphaned recipes | go to "Unfiled" under owner's My Cook Books |
| Node move | only within a tree with Contribute+ rights |
| Language/units | English; metric by convention, free text |
| Import | JSON file, AI conversion done outside the app (no API keys); preview with per-group destination; duplicates warn + rename/skip; per-chapter files for big books |

## Building locally
Use `docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build` (the default compose file pulls the published image). Releases: push a `v*` tag; `.github/workflows/publish.yml` publishes to GHCR.
