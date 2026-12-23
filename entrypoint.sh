#!/bin/sh
set -e

# Wait for MySQL and apply migrations
until flask db upgrade; do
  echo "Database not ready (or migration failed), retrying in 3s..."
  sleep 3
done

flask bootstrap-admin

exec gunicorn --bind 0.0.0.0:8000 --workers 2 --access-logfile - wsgi:app
