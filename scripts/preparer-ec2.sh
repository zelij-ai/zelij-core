#!/bin/sh
# Zelij Core sur AWS : prépare une instance EC2 Amazon Linux 2023 neuve, avant scripts/installer.sh.
#
#   curl -fsSLO https://raw.githubusercontent.com/zelij-ai/zelij-core/main/scripts/preparer-ec2.sh
#   less preparer-ec2.sh && sudo sh preparer-ec2.sh
#
# Ce que fait ce script, et rien d'autre :
#   1. il installe Docker par dnf et le démarre à chaque allumage de l'instance ;
#   2. il pose le plugin « docker compose », absent des paquets d'Amazon Linux : une version fixée, téléchargée chez Docker
#      et refusée si son empreinte SHA-256 n'est pas celle écrite ci-dessous ;
#   3. il ajoute votre compte au groupe docker (à vous de vous reconnecter ensuite) ;
#   4. il crée un fichier d'échange de 1 Go s'il n'y en a aucun : sur une instance à 1 Go de mémoire, le bureau démarre mal sans.
# Il ne touche ni au groupe de sécurité, ni à l'adresse IP, ni à votre compte AWS, et ne lit aucune clé : ces réglages se
# font de votre main, docs/AWS.md les donne un par un. Relancé, il ne refait que ce qui manque.
#
# Options :   --aide     ce texte
# Réglages :  ZELIJ_UTILISATEUR=compte (celui qui a lancé sudo, sinon ec2-user)
#             ZELIJ_SWAP_MO=1024 (0 : pas de fichier d'échange)
#             ZELIJ_COMPOSE_VERSION=vX.Y.Z avec ZELIJ_COMPOSE_SHA256=empreinte (les deux ensemble, pour une autre version)
set -eu

COMPOSE_VERSION="v5.8.1"
COMPOSE_SHA256_x86_64="cf2713394ca63900da5d00e0be12045634cea93a504e1ab2f2ae24eed7f2d359"
COMPOSE_SHA256_aarch64="e169103deb35aa6633a78eca0a2a0658275d573dd689a33c839c71badfa00cce"

RACINE="${ZELIJ_RACINE:-}"          # vide sur une vraie instance ; un dossier d'essai dans les tests
UTILISATEUR="${ZELIJ_UTILISATEUR:-${SUDO_USER:-ec2-user}}"
SWAP_MO="${ZELIJ_SWAP_MO:-1024}"
ECHANGE="$RACINE/swapfile"
PLUGINS="$RACINE/usr/local/lib/docker/cli-plugins"

case "${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}" in fr*) FR=1 ;; *) FR=0 ;; esac
dire() { if [ "$FR" = 1 ]; then printf '%s\n' "$1"; else printf '%s\n' "$2"; fi; }
arret() { dire "Arrêt : $1" "Stopped: $2" >&2; exit 1; }

for argument in "$@"; do
  case "$argument" in
    --aide|--help|-h) sed -n '2,19p' "$0" 2>/dev/null | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) arret "option inconnue : $argument (--aide)" "unknown option: $argument (--aide)" ;;
  esac
done

case "$SWAP_MO" in ''|*[!0-9]*) arret "ZELIJ_SWAP_MO doit être un nombre de Mo" "ZELIJ_SWAP_MO must be a number of MB" ;; esac
case "$UTILISATEUR" in ''|*[!A-Za-z0-9._-]*) arret "ZELIJ_UTILISATEUR n'est pas un nom de compte" "ZELIJ_UTILISATEUR is not an account name" ;; esac

[ "$(id -u)" = 0 ] || arret "ce script installe des paquets : lancez-le avec sudo" "this script installs packages: run it with sudo"
systeme="$(sed -n 's/^ID="\{0,1\}\([^"]*\)"\{0,1\}$/\1/p' "$RACINE/etc/os-release" 2>/dev/null | head -n 1)"
version="$(sed -n 's/^VERSION_ID="\{0,1\}\([^"]*\)"\{0,1\}$/\1/p' "$RACINE/etc/os-release" 2>/dev/null | head -n 1)"
[ "$systeme" = amzn ] && [ "$version" = 2023 ] || arret \
  "ce script est écrit pour Amazon Linux 2023 (trouvé : ${systeme:-inconnu} ${version:-}). Ailleurs, installez Docker et Docker Compose par la voie de votre système." \
  "this script is written for Amazon Linux 2023 (found: ${systeme:-unknown} ${version:-}). Elsewhere, install Docker and Docker Compose your system's way."

case "$(uname -m)" in
  x86_64) ARCHI=x86_64; SOMME="$COMPOSE_SHA256_x86_64" ;;
  aarch64|arm64) ARCHI=aarch64; SOMME="$COMPOSE_SHA256_aarch64" ;;
  *) arret "architecture non prévue : $(uname -m)" "unsupported architecture: $(uname -m)" ;;
esac
if [ -n "${ZELIJ_COMPOSE_VERSION:-}" ] || [ -n "${ZELIJ_COMPOSE_SHA256:-}" ]; then
  [ -n "${ZELIJ_COMPOSE_VERSION:-}" ] && [ -n "${ZELIJ_COMPOSE_SHA256:-}" ] || arret \
    "ZELIJ_COMPOSE_VERSION et ZELIJ_COMPOSE_SHA256 vont ensemble : une autre version sans son empreinte n'est pas installée" \
    "ZELIJ_COMPOSE_VERSION and ZELIJ_COMPOSE_SHA256 go together: another version without its checksum is not installed"
  COMPOSE_VERSION="$ZELIJ_COMPOSE_VERSION"; SOMME="$ZELIJ_COMPOSE_SHA256"
fi
case "$COMPOSE_VERSION" in v[0-9]*.[0-9]*.[0-9]*) ;; *) arret "ZELIJ_COMPOSE_VERSION doit ressembler à v5.8.1" "ZELIJ_COMPOSE_VERSION must look like v5.8.1" ;; esac
case "$SOMME" in *[!0-9a-f]*) arret "ZELIJ_COMPOSE_SHA256 n'est pas une empreinte SHA-256" "ZELIJ_COMPOSE_SHA256 is not a SHA-256 checksum" ;; esac
[ "${#SOMME}" = 64 ] || arret "ZELIJ_COMPOSE_SHA256 n'est pas une empreinte SHA-256" "ZELIJ_COMPOSE_SHA256 is not a SHA-256 checksum"
ADRESSE="${ZELIJ_COMPOSE_URL:-https://github.com/docker/compose/releases/download/$COMPOSE_VERSION/docker-compose-linux-$ARCHI}"

# 1. Docker
if command -v docker >/dev/null 2>&1; then
  dire "Docker est déjà installé." "Docker is already installed."
else
  dire "Installation de Docker (dnf)…" "Installing Docker (dnf)…"
  dnf install -y docker
fi
systemctl enable --now docker

# 2. Le plugin « docker compose »
if docker compose version >/dev/null 2>&1; then
  dire "Docker Compose est déjà là." "Docker Compose is already there."
else
  dire "Installation de Docker Compose $COMPOSE_VERSION ($ARCHI)…" "Installing Docker Compose $COMPOSE_VERSION ($ARCHI)…"
  TMP="$(mktemp -d)"
  trap 'rm -rf "$TMP"' EXIT INT TERM
  curl -fsSL "$ADRESSE" -o "$TMP/docker-compose" || arret "téléchargement impossible : $ADRESSE" "download failed: $ADRESSE"
  printf '%s  %s\n' "$SOMME" "$TMP/docker-compose" | sha256sum -c - >/dev/null 2>&1 || arret \
    "l'empreinte du fichier téléchargé n'est pas celle attendue : rien n'est installé" \
    "the downloaded file does not match the expected checksum: nothing is installed"
  mkdir -p "$PLUGINS"
  install -m 0755 "$TMP/docker-compose" "$PLUGINS/docker-compose"
fi

# 3. Le compte qui lancera le bureau
if id "$UTILISATEUR" >/dev/null 2>&1; then
  usermod -aG docker "$UTILISATEUR"
else
  dire "Le compte $UTILISATEUR n'existe pas : personne n'est ajouté au groupe docker." "No $UTILISATEUR account: nobody is added to the docker group."
fi

# 4. Le fichier d'échange
if [ "$SWAP_MO" = 0 ]; then
  dire "Pas de fichier d'échange (ZELIJ_SWAP_MO=0)." "No swap file (ZELIJ_SWAP_MO=0)."
elif [ -n "$(swapon --noheadings --show 2>/dev/null)" ] || [ -e "$ECHANGE" ]; then
  dire "Un espace d'échange existe déjà : il n'est pas modifié." "Swap space already exists: left untouched."
else
  dire "Création d'un fichier d'échange de $SWAP_MO Mo…" "Creating a $SWAP_MO MB swap file…"
  ( umask 077 && dd if=/dev/zero of="$ECHANGE" bs=1M count="$SWAP_MO" status=none )
  chmod 600 "$ECHANGE"
  mkswap "$ECHANGE" >/dev/null
  swapon "$ECHANGE"
  grep -q "^/swapfile " "$RACINE/etc/fstab" 2>/dev/null || printf '/swapfile none swap sw 0 0\n' >> "$RACINE/etc/fstab"
fi

if [ "$FR" = 1 ]; then cat <<FIN

L'instance est prête.
  1. Déconnectez-vous puis reconnectez-vous : le compte $UTILISATEUR parle alors à Docker sans sudo.
  2. Installez le bureau :  curl -fsSL https://raw.githubusercontent.com/zelij-ai/zelij-core/main/scripts/installer.sh | sh
  3. Adresse fixe, ports 80 et 443, https, envoi des mails : docs/AWS.md.
FIN
else cat <<FIN

The instance is ready.
  1. Log out and back in: the $UTILISATEUR account then reaches Docker without sudo.
  2. Install the office:  curl -fsSL https://raw.githubusercontent.com/zelij-ai/zelij-core/main/scripts/installer.sh | sh
  3. Fixed address, ports 80 and 443, https, outgoing mail: docs/AWS.en.md.
FIN
fi
