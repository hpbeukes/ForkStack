# Installing ForkStack

ForkStack is supported **only via Docker** (web app + MySQL). The image is published at
`ghcr.io/hpbeukes/forkstack`.

## 1. Docker (any Linux/Windows/macOS host)
```
mkdir forkstack && cd forkstack
curl -O https://raw.githubusercontent.com/hpbeukes/ForkStack/main/docker-compose.yml
curl -o .env https://raw.githubusercontent.com/hpbeukes/ForkStack/main/.env.example
# edit .env: SECRET_KEY, MYSQL_PASSWORD, MYSQL_ROOT_PASSWORD, admin email/password, FORKSTACK_PORT
docker compose up -d
```
Browse to `http://<host>:<FORKSTACK_PORT>` (default 8473).

**Update:** `docker compose pull && docker compose up -d` (database migrations run automatically on start).
**Pin a version:** set `FORKSTACK_IMAGE=ghcr.io/hpbeukes/forkstack:1.0.0` in `.env`.
Generate a secret key: `python -c "import secrets; print(secrets.token_hex(32))"`.

## 2. Proxmox (LXC)
Run the same Docker setup inside an LXC container:
1. Create a Debian 12 (or Ubuntu LTS) container. **Unprivileged** is fine; 1 core, 1 GB RAM, 8 GB disk is plenty.
2. In the container's **Options → Features** enable **Nesting** and **keyctl**, then start it.
3. Inside the container install Docker: `curl -fsSL https://get.docker.com | sh`
4. Follow section 1 above.

If Docker misbehaves in your LXC (storage drivers, AppArmor), use a small VM instead – the steps are identical.
Back up the whole container with Proxmox backups, plus a `mysqldump` (see [Configuration.md](Configuration.md)).

## 3. Exposing it to the internet
- Put it behind a reverse proxy that terminates **HTTPS** (Caddy, Nginx Proxy Manager, Traefik) forwarding to `http://<host>:<FORKSTACK_PORT>`, and set `FORKSTACK_HTTPS=true`.
- Change **all** default passwords in `.env` before first start (the admin is created from it only once; later change it in the app).
- Never publish the MySQL port – the compose file does not expose it; keep it that way.
- Registration requires admin approval (**Users** page). There is no password-reset email; an admin sets a new password there.
- Back up regularly and keep the image updated.

## Building from source (developers)
`docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build` – see [Development.md](Development.md).

## Publishing a release (maintainer)
Releases are triggered by a **tag**, not by a pull request:
1. Merge the PR into `main`.
2. Tag the merged commit: `git checkout main && git pull && git tag v1.1.0 && git push origin v1.1.0`
   (or on GitHub: **Releases → Draft a new release → choose/create tag `v1.1.0` on `main` → Publish**).
3. The Action builds a multi-arch image (amd64 + arm64) and pushes `:1.1.0`, `:1.1` and `:latest` to GHCR.

Manual runs on a branch (**Actions → Publish image → Run workflow**) push only `:<branch-name>` and never `:latest`.
After the first push, set the package visibility to **Public** (GitHub → Packages → forkstack → Package settings).

The running version is shown in the footer of every page: the tag for releases (`v1.1.0`), `<branch>-<commit>` for branch
builds, and `dev` when built locally without a version.
