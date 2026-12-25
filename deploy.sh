#!/usr/bin/env bash
# Publica la ficha: web/ → lab.catastral.cl/ficha (estático) y api/ → servicio ficha-predio (systemd) en el mismo servidor.
# El servidor se pasa por entorno; nunca va en el repo.  Uso: DEPLOY_HOST=usuario@servidor ./deploy.sh [--solo-web|--solo-api]
set -euo pipefail
VPS="${DEPLOY_HOST:?define DEPLOY_HOST=usuario@servidor}"; DEST="${DEPLOY_DEST:-/var/www/lab.catastral.cl}"; APP="${DEPLOY_APP:-/opt/ficha_predio}"
cd "$(dirname "$0")"
if [ "${1:-}" != "--solo-api" ]; then
  rsync -a --chmod=Fu=rw,Fgo=r web/index.html "$VPS:$DEST/ficha.html"
  rsync -a --chmod=Fu=rw,Fgo=r,Du=rwx,Dgo=rx web/ficha.js web/lib "$VPS:$DEST/"
  curl -s -o /dev/null -w "lab.catastral.cl/ficha -> %{http_code}\n" https://lab.catastral.cl/ficha
fi
if [ "${1:-}" != "--solo-web" ]; then
  rsync -a --chmod=Fu=rw,Fgo=r api/ficha_api.py "$VPS:$APP/ficha_api.py"
  ssh "$VPS" "systemctl restart ficha-predio && sleep 6 && systemctl is-active ficha-predio"
  curl -s -w "\nlab.catastral.cl/api/ficha/salud -> %{http_code}\n" https://lab.catastral.cl/api/ficha/salud
fi
