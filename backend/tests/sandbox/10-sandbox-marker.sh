#!/bin/sh
# Runs once, when the disposable test database is first created (docker-entrypoint-initdb.d).
# Writes the per-run token into the database itself. The application compares it with
# ARTY_SANDBOX_TOKEN before any destructive operation (backend/app/core/safety.py).
set -eu
: "${ARTY_SANDBOX_TOKEN:?ARTY_SANDBOX_TOKEN must be set}"
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -c "ALTER DATABASE \"$POSTGRES_DB\" SET arty.sandbox_token = '$ARTY_SANDBOX_TOKEN'"
