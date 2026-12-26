#!/usr/bin/env bash
# Restore a pg_dump custom-format backup into the compose PostgreSQL.
#
# Usage:
#   scripts/restore_db.sh <backup.dump> --yes [--target-db NAME]
#
# Safety:
#   - refuses to run without --yes;
#   - validates the PGDMP header before touching anything;
#   - takes an automatic pre-restore safety backup of the live database;
#   - stops backend/frontend while the live database is replaced and always
#     restarts them afterwards (even on failure);
#   - replaces the public schema and restores in one transaction, so a failed
#     restore rolls back to the prior state.
#
# Restore drill into a throwaway database (live data untouched):
#   scripts/restore_db.sh backups/db_YYYYMMDD_HHMMSS.dump --yes --target-db skillbridge_restore_drill
#   docker compose exec db dropdb -U "$POSTGRES_USER" skillbridge_restore_drill
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

usage() {
  sed -n '2,17p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
}

FILE=""
CONFIRM=0
TARGET=""
while [ $# -gt 0 ]; do
  case "$1" in
    --yes) CONFIRM=1; shift ;;
    --target-db)
      [ $# -ge 2 ] || { echo "error: --target-db needs a database name" >&2; exit 2; }
      TARGET="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    -*) echo "error: unknown option: $1" >&2; usage >&2; exit 2 ;;
    *)
      [ -z "$FILE" ] || { echo "error: only one backup file may be given" >&2; exit 2; }
      FILE="$1"; shift ;;
  esac
done

[ -n "$FILE" ] || { usage >&2; exit 2; }
[ -f "$FILE" ] || { echo "error: backup file not found: $FILE" >&2; exit 1; }
magic="$(head -c 5 "$FILE" || true)"
if [ "$magic" != "PGDMP" ]; then
  echo "error: not a PostgreSQL custom-format dump (PGDMP header missing)" >&2
  exit 1
fi

TARGET="${TARGET:-${RESTORE_DB:-}}"

if [ "$CONFIRM" -ne 1 ]; then
  echo "Refusing to restore without --yes: existing data in the target database will be replaced." >&2
  exit 1
fi

if ! docker compose ps --status running --services 2>/dev/null | grep -qx db; then
  echo "error: compose service 'db' is not running (run from the project root)" >&2
  exit 1
fi

LIVE_DB="$(docker compose exec -T db sh -c 'printf %s "$POSTGRES_DB"')"
PGUSER_NAME="$(docker compose exec -T db sh -c 'printf %s "$POSTGRES_USER"')"
TARGET_NAME="${TARGET:-$LIVE_DB}"
[ -n "$TARGET_NAME" ] && [ -n "$PGUSER_NAME" ] || {
  echo "error: could not determine database/user from the db container" >&2; exit 1; }

IS_LIVE=0
[ "$TARGET_NAME" = "$LIVE_DB" ] && IS_LIVE=1

if [ "$IS_LIVE" -eq 1 ] && [ "${SKIP_PRE_RESTORE_BACKUP:-0}" != "1" ]; then
  echo "Taking pre-restore safety backup of '$LIVE_DB'..."
  "$ROOT/scripts/backup_db.sh" "$ROOT/backups/db_pre_restore_$(date -u +%Y%m%d_%H%M%S).dump"
fi

STOPPED=0
restore_services() {
  if [ "$STOPPED" -eq 1 ]; then
    echo "Restarting backend and frontend..."
    docker compose start backend frontend >/dev/null || true
    STOPPED=0
  fi
}
trap restore_services EXIT

if [ "$IS_LIVE" -eq 1 ]; then
  echo "Stopping backend/frontend to release database connections..."
  docker compose stop backend frontend >/dev/null
  STOPPED=1
fi

# Ensure the target database exists (restore drills use a throwaway database).
docker compose exec -T db sh -c '
  exists=$(psql -U "$1" -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname = '"'"'$2'"'"'")
  if [ -z "$exists" ]; then createdb -U "$1" "$2"; fi
' sh "$PGUSER_NAME" "$TARGET_NAME"

echo "Restoring $FILE into database '$TARGET_NAME' in a single transaction..."
{
  printf 'DROP SCHEMA IF EXISTS public CASCADE;\nCREATE SCHEMA public;\n'
  docker compose exec -T db pg_restore -U "$PGUSER_NAME" --no-owner --no-privileges -f - < "$FILE"
} | docker compose exec -T db psql -v ON_ERROR_STOP=1 --single-transaction \
      -U "$PGUSER_NAME" -d "$TARGET_NAME" >/dev/null

restore_services

echo "Restored '$TARGET_NAME' successfully."
docker compose exec -T db psql -U "$PGUSER_NAME" -d "$TARGET_NAME" -tAc \
  "SELECT CASE WHEN to_regclass('public.alembic_version') IS NULL THEN 'alembic=none'
               ELSE 'alembic=' || (SELECT version_num FROM alembic_version LIMIT 1) END;"
docker compose exec -T db psql -U "$PGUSER_NAME" -d "$TARGET_NAME" -tAc \
  "SELECT 'users=' || count(*) FROM users;" 2>/dev/null || true
echo "For a restore drill, drop the throwaway database afterwards:"
echo "  docker compose exec db dropdb -U \"\$POSTGRES_USER\" $TARGET_NAME"
