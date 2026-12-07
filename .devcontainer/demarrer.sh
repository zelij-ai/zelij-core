#!/bin/sh
# Démarre la démonstration dans un espace de développement (GitHub Codespaces, Dev Containers) : entreprise fictive, agents
# simulés, base temporaire, aucune clé. Le bureau contrôle l'origine des formulaires : dans Codespaces, l'adresse publique du
# port transféré est donnée par l'hébergeur, on la lui passe ; ailleurs, c'est http://localhost:8000.
set -eu
export CORE_DEMO=1 CORE_ENV=demo DATABASE_URL=sqlite:////tmp/demo.sqlite SAUVEGARDES_DIR=/tmp/sauvegardes
if [ -n "${CODESPACE_NAME:-}" ] && [ -n "${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN:-}" ]; then
  export APP_ORIGIN="https://${CODESPACE_NAME}-8000.${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN}"
  export FORWARDED_ALLOW_IPS="*"      # seul le tunnel de l'hébergeur atteint ce port
else
  export APP_ORIGIN="${APP_ORIGIN:-http://localhost:8000}"
fi
python -m core.schema
exec uvicorn core.bureau.app:app --host 0.0.0.0 --port 8000 --proxy-headers --no-server-header
