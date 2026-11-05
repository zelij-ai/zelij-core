#!/bin/sh
# Entrée de l'image Zelij Core. Production par défaut (CORE_ENV=production, comme le dit docs/INSTALLATION.md).
# `docker run --rm -p 127.0.0.1:8000:8000 -e CORE_DEMO=1 ghcr.io/zelij-ai/zelij-core` suffit à la démonstration : les variables
# qu'elle demande (base SQLite temporaire, origine locale, sauvegardes en /tmp) prennent ici leur valeur si elles ne sont pas
# données. Une valeur explicite l'emporte toujours ; CORE_ENV=production donné avec CORE_DEMO=1 reste refusé par core/demo.py.
set -eu
if [ "${CORE_DEMO:-}" = "1" ]; then
  export CORE_ENV="${CORE_ENV:-demo}"
  export DATABASE_URL="${DATABASE_URL:-sqlite:////tmp/demo.sqlite}"
  export APP_ORIGIN="${APP_ORIGIN:-http://localhost:8000}"
  export SAUVEGARDES_DIR="${SAUVEGARDES_DIR:-/tmp/sauvegardes}"
else
  export CORE_ENV="${CORE_ENV:-production}"
fi
python -m core.schema
exec uvicorn core.bureau.app:app --host 0.0.0.0 --port 8000 --proxy-headers --no-server-header
