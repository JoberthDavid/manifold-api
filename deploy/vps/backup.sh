#!/usr/bin/env bash
# Cópia dos três bancos (pg_dumpall comprimido) em ./backups, mantendo 14
# dias. Rode nesta pasta, à mão ou pelo cron (docs/deploy-vps.md).
#
# Os arquivos do SICRO ficam no S3, fora desta cópia. Copie também os
# backups para fora da VPS de vez em quando.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p backups
file="backups/eng-$(date +%Y-%m-%d_%H%M).sql.gz"
docker compose exec -T postgres pg_dumpall -U eng | gzip > "$file"
find backups -name 'eng-*.sql.gz' -mtime +14 -delete
echo "backup: $file ($(du -h "$file" | cut -f1))"
