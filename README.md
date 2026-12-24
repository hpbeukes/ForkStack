# ForkStack

Simple self-hosted recipe site (Flask + MySQL, run with Docker). Tree-organised cookbooks,
per-user sharing circle (global read/contribute level) with a "Shared" toggle on nodes or single recipes, optional dish image, grouped ingredients/method,
print and PDF output.

**Status:** v1 implemented – see [Design.md](Design.md). License: MIT.

## Quick start
Full instructions (Docker, Proxmox LXC, HTTPS) are in [INSTALL.md](INSTALL.md). In short:
```
copy .env.example .env     # edit: FORKSTACK_PORT, SECRET_KEY, DB passwords, admin email/password
docker compose up -d       # pulls ghcr.io/hpbeukes/forkstack
```
To build from source instead: `docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build`.
Browse to `http://<host>:<FORKSTACK_PORT>` (default 8473) and log in with the admin from `.env`.
New users register on the site and must be approved under **Users** (admin only).
Data lives in the `forkstack_db` Docker volume. To change the port, edit `FORKSTACK_PORT` in `.env` and run `docker compose up -d`.

## Docs
- [INSTALL.md](INSTALL.md) – Docker, Proxmox LXC, HTTPS, releases
- [Design.md](Design.md) – architecture, data model, behaviour, decisions
- [Permissions.md](Permissions.md) – sharing and rights rules
- [Import.md](Import.md) – JSON recipe import (PDF/Word cookbooks via AI)
- [Configuration.md](Configuration.md) – environment variables, backup, HTTPS
- [Development.md](Development.md) – local dev, tests, migrations, decision log
