#!/bin/sh
# Zelij Core : installation en une ligne, sur une machine qui a Docker.
#
#   curl -fsSL https://raw.githubusercontent.com/zelij-ai/zelij-core/main/scripts/installer.sh | sh
#
# Ce que fait ce script, et rien d'autre :
#   1. il vérifie que Docker et Docker Compose sont là (il n'installe rien sur la machine, il ne demande jamais sudo) ;
#   2. il récupère les sources de la version ci-dessous dans le dossier ./zelij-core ;
#   3. il écrit .env avec un mot de passe de base et une clé de session tirés au hasard SUR CETTE MACHINE ;
#   4. il démarre le bureau sur http://localhost:8000, joignable depuis cette machine seulement.
# Il ne demande ni ne lit aucune clé : la clé du modèle se pose ensuite à la main dans .env. Relancé dans le même dossier,
# il met à jour sans toucher à .env. Lisez-le avant de le lancer, c'est fait pour :
#   curl -fsSLO https://raw.githubusercontent.com/zelij-ai/zelij-core/main/scripts/installer.sh && less installer.sh && sh installer.sh
#
# Options :   --demo     la démonstration seulement (entreprise fictive, aucune clé, rien n'est gardé)
#             --aide     ce texte
# Réglages :  ZELIJ_DIR=dossier (./zelij-core)   ZELIJ_VERSION=vX.Y.Z   ZELIJ_EMAIL=vous@domaine (adresse du fondateur)
#             ZELIJ_PORT=8000
# Mise en ligne en https, SMTP, sauvegardes : docs/INSTALLATION.md, chapitre 5 et suivants.
set -eu

VERSION="${ZELIJ_VERSION:-v0.10.0}"
DOSSIER="${ZELIJ_DIR:-zelij-core}"
PORT="${ZELIJ_PORT:-8000}"
DEPOT="https://github.com/zelij-ai/zelij-core"
IMAGE="ghcr.io/zelij-ai/zelij-core"
ARCHIVE="${ZELIJ_ARCHIVE_URL:-$DEPOT/archive/refs/tags/$VERSION.tar.gz}"

case "${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}" in fr*) FR=1 ;; *) FR=0 ;; esac
dire() { if [ "$FR" = 1 ]; then printf '%s\n' "$1"; else printf '%s\n' "$2"; fi; }
arret() { dire "Arrêt : $1" "Stopped: $2" >&2; exit 1; }
il_faut() { command -v "$1" >/dev/null 2>&1 || arret "$1 est introuvable. $2" "$1 not found. $3"; }

MODE=installer
for argument in "$@"; do
  case "$argument" in
    --demo) MODE=demo ;;
    --aide|--help|-h) sed -n '2,19p' "$0" 2>/dev/null | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) arret "option inconnue : $argument (--demo, --aide)" "unknown option: $argument (--demo, --aide)" ;;
  esac
done

case "$VERSION" in v[0-9]*.[0-9]*.[0-9]*) ;; *) arret "ZELIJ_VERSION doit ressembler à v0.10.0" "ZELIJ_VERSION must look like v0.10.0" ;; esac
case "$PORT" in ''|*[!0-9]*) arret "ZELIJ_PORT doit être un nombre" "ZELIJ_PORT must be a number" ;; esac
case "${ZELIJ_EMAIL:-}" in *[!A-Za-z0-9@._+-]*) arret "ZELIJ_EMAIL n'est pas une adresse" "ZELIJ_EMAIL is not an address" ;; esac

il_faut docker "Installez Docker : https://docs.docker.com/get-docker/" "Install Docker: https://docs.docker.com/get-docker/"
docker info >/dev/null 2>&1 || arret "Docker ne répond pas (est-il démarré ? votre compte y a-t-il accès ?)" "Docker is not answering (is it running? may your user reach it?)"

if [ "$MODE" = demo ]; then
  dire "Démonstration de Zelij Core $VERSION : http://localhost:$PORT (Ctrl+C pour arrêter, rien n'est gardé)." \
       "Zelij Core $VERSION demonstration: http://localhost:$PORT (Ctrl+C to stop, nothing is kept)."
  exec docker run --rm -p "127.0.0.1:$PORT:8000" -e CORE_DEMO=1 -e "APP_ORIGIN=http://localhost:$PORT" "$IMAGE:$VERSION"
fi

docker compose version >/dev/null 2>&1 || arret "Docker Compose (la commande « docker compose ») est introuvable : https://docs.docker.com/compose/install/" \
                                                "Docker Compose (the \"docker compose\" command) not found: https://docs.docker.com/compose/install/"
il_faut curl "Installez curl avec le gestionnaire de paquets de votre système." "Install curl with your system's package manager."
il_faut tar "Installez tar avec le gestionnaire de paquets de votre système." "Install tar with your system's package manager."

hasard() { od -An -N"$1" -tx1 /dev/urandom | tr -d ' \n'; }

# Remplace la valeur d'une variable de .env seulement si elle est vide ; l'ajoute si la ligne n'existe pas. Jamais d'écrasement.
poser() {
  cle="$1"; valeur="$2"; fichier="$3"
  if grep -q "^$cle=" "$fichier"; then
    grep -q "^$cle=\$" "$fichier" || return 0
    awk -v c="$cle" -v v="$valeur" 'BEGIN { FS = "=" } $0 == c "=" { print c "=" v; next } { print }' "$fichier" > "$fichier.neuf" && mv "$fichier.neuf" "$fichier"
  else
    printf '%s=%s\n' "$cle" "$valeur" >> "$fichier"
  fi
}

mkdir -p "$DOSSIER"
cd "$DOSSIER"
if [ -f docker-compose.yml ] && ! grep -q "^name: zelij-core\$" docker-compose.yml; then
  arret "le dossier $DOSSIER contient déjà autre chose que Zelij Core" "the folder $DOSSIER already holds something other than Zelij Core"
fi

dire "Zelij Core $VERSION → $(pwd)" "Zelij Core $VERSION → $(pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT INT TERM
curl -fsSL "$ARCHIVE" -o "$TMP/sources.tar.gz" || arret "téléchargement impossible : $ARCHIVE" "download failed: $ARCHIVE"
mkdir "$TMP/x"
tar -xzf "$TMP/sources.tar.gz" -C "$TMP/x" --strip-components=1 || arret "archive illisible" "unreadable archive"
[ -f "$TMP/x/docker-compose.yml" ] && [ -f "$TMP/x/.env.example" ] || arret "l'archive n'est pas celle de Zelij Core" "this archive is not Zelij Core"
# Les sources seulement : .env, data/ et portraits/ (vos réglages, vos données, vos photos) ne sont jamais remplacés.
( cd "$TMP/x" && tar -cf - --exclude ./.env --exclude ./data --exclude ./portraits . ) | tar -xf -
[ -d portraits ] || cp -R "$TMP/x/portraits" portraits

if [ -f .env ]; then
  dire "Le fichier .env existe déjà : il n'est pas modifié." ".env already exists: left untouched."
  NEUF=0
else
  NEUF=1
  ( umask 077 && cp .env.example .env )
  poser CORE_DB_PASSWORD "$(hasard 24)" .env
  poser SECRET_KEY "$(hasard 32)" .env
  [ -z "${ZELIJ_EMAIL:-}" ] || poser FONDATEUR_EMAIL "$ZELIJ_EMAIL" .env
  [ "$PORT" = 8000 ] || { awk -v p="$PORT" '$0 == "CORE_PORT=8000" { print "CORE_PORT=" p; next } $0 == "APP_ORIGIN=http://localhost:8000" { print "APP_ORIGIN=http://localhost:" p; next } { print }' .env > .env.neuf && mv .env.neuf .env; }
  {
    printf '\n# --- Écrit par scripts/installer.sh.\n'
    printf '# Installation locale, joignable depuis cette machine seulement : sans SMTP, le lien de connexion est écrit dans les journaux.\n'
    printf '# Avant toute mise en ligne (docs/INSTALLATION.md, chapitre 5) : retirez cette ligne, renseignez FONDATEUR_EMAIL et SMTP_*.\n'
    printf 'CORE_ENV=local\n'
    printf "# Version de l'image suivie par ce dossier. Pour mettre à jour : relancez le script.\n"
  } >> .env
  chmod 600 .env
fi
if grep -q "^CORE_IMAGE_TAG=" .env; then
  awk -v v="$VERSION" '/^CORE_IMAGE_TAG=/ { print "CORE_IMAGE_TAG=" v; next } { print }' .env > .env.neuf && cat .env.neuf > .env && rm -f .env.neuf
else
  printf 'CORE_IMAGE_TAG=%s\n' "$VERSION" >> .env
fi

dire "Démarrage (la première fois, l'image se télécharge)…" "Starting (the image is downloaded the first time)…"
if grep -q "^COMPOSE_FILE=" .env; then
  # Le dossier dit déjà quels fichiers Compose il suit (posé plus bas à la première installation, ou par vous) : on le respecte.
  docker compose pull core-app || true
  docker compose up -d
elif docker compose -f docker-compose.yml -f docker-compose.image.yml pull core-app; then
  # L'image publiée est là : le dossier la suit désormais, et un simple « docker compose up -d » suffit ensuite.
  printf 'COMPOSE_PATH_SEPARATOR=:\nCOMPOSE_FILE=docker-compose.yml:docker-compose.image.yml\n' >> .env
  docker compose up -d
else
  dire "Image publiée indisponible : construction sur place (quelques minutes)." "Published image unavailable: building locally (a few minutes)."
  docker compose up -d --build
fi

PORT_REEL="$(sed -n 's/^CORE_PORT=//p' .env | tail -n 1)"
PORT_REEL="${PORT_REEL:-8000}"
ok=0; essais=0
while [ "$essais" -lt 60 ]; do
  if curl -fs "http://127.0.0.1:$PORT_REEL/healthz" >/dev/null 2>&1; then ok=1; break; fi
  essais=$((essais + 1)); sleep "${ZELIJ_ATTENTE:-2}"
done
[ "$ok" = 1 ] || arret "le bureau ne répond pas encore. Regardez : cd $(pwd) && docker compose logs core-app" \
                        "the office is not answering yet. Look at: cd $(pwd) && docker compose logs core-app"

if [ "$FR" = 1 ]; then cat <<FIN

Le bureau tourne : http://localhost:$PORT_REEL

Trois gestes pour finir :
  1. Votre clé de modèle : ouvrez $(pwd)/.env, renseignez ANTHROPIC_API_KEY (ou un autre fournisseur, voir le fichier),
     puis : cd $(pwd) && docker compose up -d
  2. Première connexion : demandez un lien sur la page, puis lisez-le dans les journaux :
     docker compose logs core-app | grep /connexion/
     La première adresse qui entre crée l'entreprise et devient le fondateur.
  3. Un métier ? EQUIPE=media, boutique ou cabinet dans .env apprend le vôtre aux quatre agents.

Guide complet (https, SMTP, sauvegardes) : docs/INSTALLATION.md
FIN
else cat <<FIN

The office is running: http://localhost:$PORT_REEL

Three steps to finish:
  1. Your model key: open $(pwd)/.env, fill in ANTHROPIC_API_KEY (or another provider, see the file),
     then: cd $(pwd) && docker compose up -d
  2. First login: request a link on the page, then read it from the logs:
     docker compose logs core-app | grep /connexion/
     The first address that logs in creates the company and becomes the founder.
  3. A trade? EQUIPE=media, boutique or cabinet in .env teaches yours to the four agents.

Full guide (https, SMTP, backups): docs/INSTALLATION.en.md
FIN
fi
[ "$NEUF" = 0 ] || dire "Le mot de passe de la base et la clé de session ont été tirés au hasard ici ; ils ne sont dans aucun autre fichier." \
                        "The database password and the session key were generated here at random; they exist in no other file."
