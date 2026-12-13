#!/usr/bin/env bash
# Atualiza os cinco repositórios e sobe o que mudou. Rode nesta pasta.
#
#   ./atualizar.sh
#
# As migrations rodam no start de cada serviço. O worker do pricebook
# termina o arquivo em processamento antes de ser trocado (até 15 min).
set -euo pipefail
cd "$(dirname "$0")"
REPOS_DIR="${REPOS_DIR:-$(cd ../../.. && pwd)}"

for repo in manifold-api pricebook-engine composition-engine budget-engine eng-app; do
    echo "== $repo"
    git -C "$REPOS_DIR/$repo" pull --ff-only
done

docker compose up -d --build --remove-orphans
docker image prune -f >/dev/null
docker compose ps
