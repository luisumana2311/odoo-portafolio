#!/usr/bin/env bash
# Prueba de restauración: un respaldo que nunca se restauró no es un respaldo.
# Restaura el último respaldo (o el indicado) en una base temporal, compara los conteos
# con los que se guardaron al respaldar, revisa los adjuntos y borra la base temporal.
#
# Uso:  scripts/backup/restore_check.sh [carpeta_del_respaldo]
# Sale con código 1 si algo no cuadra: sirve para correrlo en una tarea programada y alertar.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
BACKUP="${1:-$(ls -d "$ROOT"/backups/*_*/ 2>/dev/null | sort | tail -1)}"
BACKUP="${BACKUP%/}"
[ -f "$BACKUP/db.dump" ] || { echo "No hay respaldo para probar (buscado en backups/)."; exit 1; }
TEMP_DB="restore_check_$(date +%s)"

# </dev/null: without it `docker compose exec` reads the rest of the manifest from stdin.
psql_db() { docker compose exec -T db sh -c "psql -U \"\$POSTGRES_USER\" -d '$1' -Atc \"$2\"" </dev/null; }
# --force: Odoo opens a connection to every database it sees, which would block a plain dropdb.
cleanup() {
    docker compose exec -T db sh -c "dropdb -U \"\$POSTGRES_USER\" --if-exists --force '$TEMP_DB'" </dev/null >/dev/null 2>&1 \
        || echo "AVISO: no se pudo borrar la base temporal '$TEMP_DB'; bórrala a mano."
}
trap cleanup EXIT

echo "Probando $(basename "$BACKUP") en la base temporal '$TEMP_DB'..."
docker compose exec -T db sh -c "createdb -U \"\$POSTGRES_USER\" '$TEMP_DB'"
docker compose exec -T db sh -c "pg_restore -U \"\$POSTGRES_USER\" -d '$TEMP_DB' --no-owner --exit-on-error" < "$BACKUP/db.dump"

FAILED=0
while IFS='=' read -r key expected; do
    case "$key" in
        count.*)
            table="${key#count.}"
            got="$(psql_db "$TEMP_DB" "SELECT count(*) FROM $table" | tr -d '[:space:]')"
            if [ "$got" = "$expected" ]; then
                printf '  ok    %-28s %s\n' "$table" "$got"
            else
                printf '  FALLA %-28s esperado %s, restaurado %s\n' "$table" "$expected" "$got"; FAILED=1
            fi ;;
        filestore_files)
            got="$(tar -tzf "$BACKUP/filestore.tar.gz" | grep -vc '/$' || true)"
            if [ "$got" = "$expected" ]; then
                printf '  ok    %-28s %s\n' "adjuntos (filestore)" "$got"
            else
                printf '  FALLA %-28s esperado %s, en el respaldo %s\n' "adjuntos (filestore)" "$expected" "$got"; FAILED=1
            fi ;;
    esac
done < "$BACKUP/manifest.txt"

# Que la base restaurada sea un Odoo utilizable, no solo tablas con filas.
admin="$(psql_db "$TEMP_DB" "SELECT login FROM res_users WHERE id = 2" | tr -d '[:space:]')"
[ -n "$admin" ] && echo "  ok    usuario administrador        $admin" || { echo "  FALLA sin usuario administrador"; FAILED=1; }

if [ "$FAILED" = 0 ]; then echo "Restauración verificada."; else echo "La restauración NO cuadra."; exit 1; fi
