#!/usr/bin/env bash
# Consistent PostgreSQL backup (custom format) for the SkillBridge compose stack.
#
# Usage:
#   scripts/backup_db.sh [output.dump]
# Env:
#   BACKUP_DIR   destination directory for the default filename (default: ./backups)
#   COMPOSE_FILE / COMPOSE_PROJECT_NAME are honored by `docker compose`.
#
# The dump is streamed from the database container so no credentials or
# temporary files are placed in the repository. Output is validated (PGDMP
# header) before the atomic rename; a failed dump never leaves a bogus backup.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
BACKUP_DIR="${BACKUP_DIR:-$ROOT/backups}"
STAMP="$(date -u +%Y%m%d_%H%M%S)"
OUT="${1:-$BACKUP_DIR/db_${STAMP}.dump}"
mkdir -p "$(dirname "$OUT")"
TMP="${OUT}.partial"

if ! docker compose ps --status running --services 2>/dev/null | grep -qx db; then
  echo "error: compose service 'db' is not running (run from the project root)" >&2
  exit 1
fi

cleanup() { rm -f "$TMP"; }
trap cleanup EXIT

docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$TMP"

magic="$(head -c 5 "$TMP" || true)"
if [ "$magic" != "PGDMP" ] || [ ! -s "$TMP" ]; then
  echo "error: backup output is not a valid PostgreSQL custom-format dump" >&2
  exit 1
fi
mv "$TMP" "$OUT"
trap - EXIT

echo "Backup written: $OUT ($(du -h "$OUT" | cut -f1))"
