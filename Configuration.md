# Configuration (planned)

All settings are environment variables, supplied through `.env` and `docker-compose.yml`.

| Variable | Purpose | Default |
|---|---|---|
| `FORKSTACK_PORT` | Host port for the website | `8473` |
| `SECRET_KEY` | Flask session signing key (required) | – |
| `MYSQL_DATABASE` / `MYSQL_USER` / `MYSQL_PASSWORD` / `MYSQL_ROOT_PASSWORD` | Database | – |
| `FORKSTACK_HTTPS` | Set `true` behind an HTTPS proxy (secure cookies) | `false` |
| `FORKSTACK_MAX_IMAGE_MB` | Max image upload size (images also resized to 1600 px) | `5` |
| `FORKSTACK_ADMIN_EMAIL` / `FORKSTACK_ADMIN_PASSWORD` | First admin, created on first start | – |

Database migrations (Alembic) run automatically when the web container starts.

Data persists in the named Docker volume `forkstack_db`.

## Backup / restore
```
docker compose exec db sh -c 'mysqldump -u root -p"$MYSQL_ROOT_PASSWORD" forkstack' > backup.sql
```
Recipe images are inside the database, so this is a complete backup.

## Exposing on the internet
Put a reverse proxy with HTTPS (Caddy, nginx, Traefik) in front of the web port and set
`FORKSTACK_HTTPS=true` (secure cookies + trusts `X-Forwarded-*` headers). Login is rate limited
(10/min per IP); registration 10/hour per IP. Consider binding the port to localhost only
(`127.0.0.1:${FORKSTACK_PORT}:8000` in `docker-compose.yml`) when a proxy runs on the same host.
There is no email feature: an admin resets forgotten passwords on the Users page.
