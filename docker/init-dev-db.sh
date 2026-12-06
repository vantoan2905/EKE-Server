#!/bin/sh
set -eu

case "$POSTGRES_DB" in ''|*[!a-zA-Z0-9_]*) echo 'Invalid POSTGRES_DB.' >&2; exit 1;; esac
case "$LEGACY_POSTGRES_DB" in ''|*[!a-zA-Z0-9_]*) echo 'Invalid LEGACY_POSTGRES_DB.' >&2; exit 1;; esac

database_exists() {
  psql -X -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname = '$1'" | grep -q '^1$'
}

if database_exists "$POSTGRES_DB"; then
  echo 'Development database already exists.'
  exit 0
fi

if database_exists "$LEGACY_POSTGRES_DB"; then
  echo 'Copying the existing database to the configured development database.'
  pg_dump --format=custom --no-owner --no-privileges -d "$LEGACY_POSTGRES_DB" -f /tmp/eke-ops.dump
  createdb -T template0 "$POSTGRES_DB"
  if ! pg_restore --exit-on-error --no-owner --no-privileges -d "$POSTGRES_DB" /tmp/eke-ops.dump; then
    echo 'Database copy failed; removing the incomplete new database.' >&2
    dropdb "$POSTGRES_DB"
    exit 1
  fi
  rm -f /tmp/eke-ops.dump
else
  echo 'Creating an empty development database.'
  createdb -T template0 "$POSTGRES_DB"
fi
