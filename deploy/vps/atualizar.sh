#!/usr/bin/env bash
# Atualiza os cinco repositórios e sobe o que mudou. Rode nesta pasta.
#
#   ./atualizar.sh
#
# As migrations rodam no start de cada serviço. O worker do pricebook
# termina o arquivo em processamento antes de ser trocado (até 15 min).
# No fim, sincroniza as integrações do manifold: as operações novas viram
# endpoints técnicos e entram nos grupos. Não gera token (isso continua no
# admin › Integrações › Ambiente › Sincronizar integrações).
set -euo pipefail
cd "$(dirname "$0")"
REPOS_DIR="${REPOS_DIR:-$(cd ../../.. && pwd)}"

for repo in manifold-api pricebook-engine composition-engine budget-engine eng-app; do
    echo "== $repo"
    git -C "$REPOS_DIR/$repo" pull --ff-only
done

docker compose up -d --build --remove-orphans

DOMAIN="$(sed -n 's/^DOMAIN=//p' .env 2>/dev/null | tail -n 1 | tr -d "\"' \r")"
echo "== sincronizando as integrações do manifold"
for i in 1 2 3 4 5 6; do
    if docker compose exec -T manifold-api python manage.py sincronizar_integracoes \
        ${DOMAIN:+--manifold-url "https://manifold.$DOMAIN"}; then
        break
    fi
    if [ "$i" = 6 ]; then
        echo "!! A sincronização falhou. Rode pelo admin: Integrações › Ambiente › Sincronizar integrações." >&2
        exit 1
    fi
    echo "   manifold ainda subindo; nova tentativa em 10 s"
    sleep 10
done
docker image prune -f >/dev/null
docker compose ps
