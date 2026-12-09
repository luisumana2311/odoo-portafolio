#!/usr/bin/env bash
# Respaldo completo de una base de Odoo: la base de datos (pg_dump) y los adjuntos (filestore).
# Sin los dos juntos el respaldo no sirve: la base apunta a archivos que viven en el filestore.
#
# Uso:  scripts/backup/backup.sh [base] [días_a_conservar]
# Deja en backups/<base>_<fecha>/: db.dump, filestore.tar.gz y manifest.txt (conteos para verificar).
set -euo pipefail

DB="${1:-demo}"
KEEP_DAYS="${2:-14}"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
STAMP="$(date +%Y%m%d_%H%M%S)"
OUT="$ROOT/backups/${DB}_${STAMP}"
cd "$ROOT"
mkdir -p "$OUT"

# Tablas que se comparan al restaurar: si cuadran, el respaldo tiene el negocio completo.
TABLES="res_partner crm_lead sale_order account_move account_move_line fleet_vehicle fleet_leasing_contract fleet_leasing_installment repair_order ir_attachment"

psql_db() { docker compose exec -T db sh -c "psql -U \"\$POSTGRES_USER\" -d '$1' -Atc \"$2\""; }

echo "Respaldando la base '$DB'..."
docker compose exec -T db sh -c "pg_dump -U \"\$POSTGRES_USER\" -Fc '$DB'" > "$OUT/db.dump"

echo "Respaldando los adjuntos..."
docker compose exec -T odoo sh -c "tar -C /var/lib/odoo/filestore -czf - '$DB'" > "$OUT/filestore.tar.gz"

{
    echo "db=$DB"
    echo "date=$STAMP"
    echo "filestore_files=$(docker compose exec -T odoo sh -c "find /var/lib/odoo/filestore/'$DB' -type f | wc -l" | tr -d '[:space:]')"
    for t in $TABLES; do
        echo "count.$t=$(psql_db "$DB" "SELECT count(*) FROM $t" | tr -d '[:space:]')"
    done
} > "$OUT/manifest.txt"

# Retención: borra respaldos de esta base con más de KEEP_DAYS días.
find "$ROOT/backups" -maxdepth 1 -type d -name "${DB}_*" -mtime "+$KEEP_DAYS" -exec rm -rf {} +

echo "Listo: $OUT ($(du -sh "$OUT" | cut -f1))"
