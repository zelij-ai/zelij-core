#!/bin/sh
# Régénère requirements-verrou.txt : toutes les dépendances de l'image, directes et tirées par d'autres, à version exacte et
# avec les empreintes SHA-256 de leurs fichiers. À lancer depuis la racine du dépôt après tout changement de requirements.txt.
# Demande `uv` (https://docs.astral.sh/uv/). Les versions fixées pour les tests (requirements-dev.txt) contraignent le verrou,
# pour que la CI et l'image tournent sur les mêmes paquets.
set -eu
[ -f requirements.txt ] && [ -f requirements-dev.txt ] || { echo "à lancer depuis la racine du dépôt" >&2; exit 1; }
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT INT TERM
tr -d '\r' < requirements.txt > "$TMP/requirements.txt"
grep -v -e '^-r' -e '^#' -e '^pytest' requirements-dev.txt | tr -d '\r' > "$TMP/contraintes.txt"
uv pip compile "$TMP/requirements.txt" -c "$TMP/contraintes.txt" --generate-hashes --universal --python-version 3.13 \
  --no-header --no-annotate -q -o "$TMP/corps.txt"
{
  cat <<'FIN'
# Verrou des dépendances : chaque paquet installé dans l'image, direct ou tiré par un autre, à version exacte et avec les
# empreintes SHA-256 de ses fichiers. L'image s'installe avec `pip install --require-hashes -r requirements-verrou.txt` :
# un fichier qui ne correspond à aucune empreinte n'entre pas. Ce fichier est généré, ne le modifiez pas à la main.
# Pour changer une dépendance : modifiez requirements.txt, puis lancez `sh scripts/verrouiller.sh` (demande uv).
# tests/test_chaine_approvisionnement.py vérifie que le verrou suit requirements.txt.
FIN
  cat "$TMP/corps.txt"
} > requirements-verrou.txt
echo "requirements-verrou.txt : $(grep -c '^[a-zA-Z0-9]' requirements-verrou.txt) paquets"
