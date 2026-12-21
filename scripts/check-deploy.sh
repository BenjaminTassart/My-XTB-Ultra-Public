#!/usr/bin/env bash
# Contrôle public. Aucun identifiant ou contenu de réponse dans les journaux.
set -euo pipefail
base=${XTB_BASE_URL%/}
if [[ ! "$base" =~ ^https://[a-zA-Z0-9.-]+$ && "$base" != http://127.0.0.1:10000 ]]; then
  echo "Origine HTTPS invalide." >&2
  exit 2
fi
[[ "$GITHUB_SHA" =~ ^[0-9a-f]{40}$ ]]
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

request() {
  curl --silent --show-error --connect-timeout 8 --max-time 40 --output "$tmp/body" \
    --write-out '%{http_code}' --header 'Cache-Control: no-cache' "$base$1"
}

for ((i=1; i<=${ATTEMPTS:-20}; i++)); do
  if [[ "$(request /api/health)" == 200 ]] &&
     jq -e --arg sha "$GITHUB_SHA" '.ok == true and .revision == $sha' "$tmp/body" >/dev/null 2>&1; then
    if [[ "$(request /api/auth/check)" != 401 ]]; then
      echo "Accès anonyme inattendu ou contrôle de connexion indisponible." >&2
      exit 1
    fi
    if [[ "$(request /)" == 200 ]] && grep -q 'id="root"' "$tmp/body"; then
      echo "Révision déployée, base joignable, accès protégé et interface disponible."
      exit 0
    fi
  fi
  echo "En attente de la version attendue ($i)."
  if ((i < ${ATTEMPTS:-20})); then sleep 20; fi
done
echo "La version attendue ou son interface reste indisponible." >&2
exit 1
