"""Installation en une ligne (0.10) : `scripts/installer.sh` récupère la version, écrit `.env` avec des secrets tirés sur la
machine, démarre le bureau en local, et ne touche plus à rien quand on le relance. Le script est exécuté ici avec un faux
`docker` (aucun conteneur) ; la CI l'exécute pour de bon dans le travail `image`, et chaque version depuis un poste vierge."""
import http.server
import io
import os
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import threading
from pathlib import Path

import pytest

from core import VERSION

RACINE = Path(__file__).resolve().parents[1]
SCRIPT = RACINE / "scripts" / "installer.sh"
UNE_LIGNE = "curl -fsSL https://raw.githubusercontent.com/zelij-ai/zelij-core/main/scripts/installer.sh | sh"


def _lire(p: str) -> str:
    return (RACINE / p).read_text(encoding="utf-8")


def test_le_script_installe_la_version_du_code_et_ne_demande_rien_au_systeme():
    brut = SCRIPT.read_bytes()
    assert b"\r" not in brut and brut.startswith(b"#!/bin/sh\n")                 # exécuté par sh : fins de ligne Unix
    s = brut.decode("utf-8")
    assert f'VERSION="${{ZELIJ_VERSION:-v{VERSION}}}"' in s                      # la version du script suit core.VERSION
    assert "set -eu" in s and len(s.splitlines()) < 200                          # court : il se lit avant de se lancer
    code = "\n".join(ligne for ligne in s.splitlines() if not ligne.lstrip().startswith("#"))
    for interdit in ("sudo ", "apt-get", "brew ", "| sh", "| bash", "eval ", "ANTHROPIC_API_KEY=", "chmod 777"):
        assert interdit not in code, interdit                                    # rien sur le système, aucune clé lue, pas de second script
    assert "/dev/urandom" in code and "chmod 600 .env" in code and "umask 077" in code
    assert '"127.0.0.1:$PORT:8000"' in code                                      # la démonstration reste sur la machine
    assert "https://github.com/zelij-ai/zelij-core" in code and "ghcr.io/zelij-ai/zelij-core" in code
    attributs = _lire(".gitattributes")
    assert "*.sh text eol=lf" in attributs and "*.yml text eol=lf" in attributs


def test_les_guides_la_ci_et_le_journal_en_parlent():
    for guide in ("README.md", "README.fr.md", "docs/INSTALLATION.md", "docs/INSTALLATION.en.md", "CHANGELOG.md", "scripts/installer.sh"):
        assert UNE_LIGNE in _lire(guide), guide
    en, fr = _lire("README.md"), _lire("README.fr.md")
    assert "**Build your 100% AI-native startup.**" in en and "**Montez votre startup 100 % native IA.**" in fr     # README.md = anglais
    assert not (RACINE / "README.en.md").exists()
    # l'essai et l'installation avant la liste des fonctions, l'image avant les écussons
    assert en.index("## Try it in one minute") < en.index("## Install in one line") < en.index("## Run") < en.index("## What the core does")
    assert fr.index("## Essayer en une minute") < fr.index("## Installer en une ligne") < fr.index("## Démarrer") < fr.index("## Ce que fait le noyau")
    for texte in (en, fr):
        assert texte.index("docs/img/aquarium.gif") < texte.index("[![ci]") < texte.index("\n## ")
        assert "https://demo.zelij.ai" in texte.split("\n## ")[0] and "CORE_ENV=local" in texte
    # la production est la valeur par défaut : les guides ne promettent plus un lien dans les journaux sans le dire
    for guide in ("docs/INSTALLATION.md", "docs/INSTALLATION.en.md", ".env.example"):
        assert "CORE_ENV=local" in _lire(guide), guide
    ci, rel = _lire(".github/workflows/ci.yml"), _lire(".github/workflows/release.yml")
    assert 'sh "$GITHUB_WORKSPACE/scripts/installer.sh"' in ci and "cmp /tmp/env.avant essai/.env" in ci and "/connexion/" in ci
    assert "scripts/installer.sh" in rel and "COMPOSE_FILE=docker-compose.yml:docker-compose.image.yml" in rel


def test_espace_de_developpement():
    import json

    conf = json.loads(_lire(".devcontainer/devcontainer.json"))
    assert conf["forwardPorts"] == [8000] and "demarrer.sh" in conf["postStartCommand"]
    demarrer = (RACINE / ".devcontainer" / "demarrer.sh").read_bytes()
    assert b"\r" not in demarrer
    d = demarrer.decode("utf-8")
    assert "CORE_DEMO=1" in d and "CORE_ENV=demo" in d and "sqlite:////tmp/demo.sqlite" in d      # la démonstration, jamais une vraie installation
    assert "ANTHROPIC" not in d and "CODESPACE_NAME" in d and "APP_ORIGIN" in d


# ---------------------------------------------------------------- le script, exécuté avec un faux docker

FAUX_DOCKER = """#!/bin/sh
echo "$*" >> "$JOURNAL_DOCKER"
case "$*" in *"pull core-app"*) [ "${FAUX_PULL:-ok}" = ok ] || exit 1 ;; esac
exit 0
"""


@pytest.fixture
def banc(tmp_path):
    if sys.platform == "win32" or not all(shutil.which(x) for x in ("sh", "curl", "tar", "awk", "od")):
        pytest.skip("le script d'installation s'exécute sur un système Unix")
    # l'archive de la version : ce que le script lit vraiment
    archive = tmp_path / "sources.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        for nom in ("docker-compose.yml", "docker-compose.image.yml", ".env.example", "portraits/README.md", "core/__init__.py"):
            donnees = (RACINE / nom).read_bytes().replace(b"\r\n", b"\n")
            info = tarfile.TarInfo(f"zelij-core-{VERSION}/{nom}")
            info.size = len(donnees)
            tar.addfile(info, io.BytesIO(donnees))
    (tmp_path / "bin").mkdir()
    docker = tmp_path / "bin" / "docker"
    docker.write_text(FAUX_DOCKER, encoding="utf-8", newline="\n")
    docker.chmod(docker.stat().st_mode | stat.S_IXUSR)
    # un « bureau » qui répond à /healthz
    (tmp_path / "srv").mkdir()
    (tmp_path / "srv" / "healthz").write_text("ok", encoding="utf-8")

    class Muet(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=str(tmp_path / "srv"), **k)

        def log_message(self, *a):
            pass

    serveur = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Muet)
    threading.Thread(target=serveur.serve_forever, daemon=True).start()
    env = {"PATH": f"{tmp_path / 'bin'}{os.pathsep}{os.environ['PATH']}", "JOURNAL_DOCKER": str(tmp_path / "docker.log"), "LANG": "fr_FR.UTF-8",
           "ZELIJ_ARCHIVE_URL": archive.as_uri(), "ZELIJ_PORT": str(serveur.server_address[1]), "ZELIJ_ATTENTE": "0", "HOME": str(tmp_path)}

    def lancer(*arguments, **reglages):
        return subprocess.run(["sh", str(SCRIPT), *arguments], cwd=tmp_path, env={**env, **reglages}, capture_output=True, text=True, timeout=120)

    yield tmp_path, lancer, serveur.server_address[1]
    serveur.shutdown()


def _env(dossier: Path) -> dict[str, str]:
    lignes = [ligne for ligne in (dossier / ".env").read_text(encoding="utf-8").splitlines() if ligne and not ligne.startswith("#") and "=" in ligne]
    assert len({ligne.split("=", 1)[0] for ligne in lignes}) == len(lignes)       # une seule ligne par variable
    return dict(ligne.split("=", 1) for ligne in lignes)


def test_installation_neuve_puis_relance(banc):
    racine, lancer, port = banc
    r = lancer(ZELIJ_EMAIL="fondatrice@atelier.example")
    assert r.returncode == 0, r.stdout + r.stderr
    dossier = racine / "zelij-core"
    e = _env(dossier)
    assert re.fullmatch(r"[0-9a-f]{48}", e["CORE_DB_PASSWORD"]) and re.fullmatch(r"[0-9a-f]{64}", e["SECRET_KEY"])
    assert e["CORE_DB_PASSWORD"] not in e["SECRET_KEY"] and e["ANTHROPIC_API_KEY"] == ""      # la clé du modèle : jamais par le script
    assert e["FONDATEUR_EMAIL"] == "fondatrice@atelier.example" and e["CORE_ENV"] == "local"
    assert e["CORE_PORT"] == str(port) and e["APP_ORIGIN"] == f"http://localhost:{port}" and e["CORE_IMAGE_TAG"] == f"v{VERSION}"
    assert e["COMPOSE_FILE"] == "docker-compose.yml:docker-compose.image.yml" and e["COMPOSE_PATH_SEPARATOR"] == ":"
    assert stat.S_IMODE((dossier / ".env").stat().st_mode) == 0o600
    assert e["SECRET_KEY"] not in r.stdout + r.stderr and e["CORE_DB_PASSWORD"] not in r.stdout + r.stderr    # rien de secret à l'écran
    assert f"http://localhost:{port}" in r.stdout and "grep /connexion/" in r.stdout
    journal = (racine / "docker.log").read_text(encoding="utf-8").splitlines()
    assert "compose -f docker-compose.yml -f docker-compose.image.yml pull core-app" in journal and "compose up -d" in journal
    assert not any("build" in ligne for ligne in journal)

    # relancé : les réglages, les photos et les secrets restent ; seule la version suivie change
    (dossier / "portraits" / "fondateur.webp").write_text("photo", encoding="utf-8")
    (dossier / "portraits" / "README.md").write_text("à moi", encoding="utf-8")
    r = lancer(ZELIJ_VERSION="v9.9.9", ZELIJ_EMAIL="autre@atelier.example")
    assert r.returncode == 0, r.stdout + r.stderr
    apres = _env(dossier)
    assert {k: v for k, v in apres.items() if k != "CORE_IMAGE_TAG"} == {k: v for k, v in e.items() if k != "CORE_IMAGE_TAG"}
    assert apres["CORE_IMAGE_TAG"] == "v9.9.9" and stat.S_IMODE((dossier / ".env").stat().st_mode) == 0o600
    assert (dossier / "portraits" / "fondateur.webp").read_text(encoding="utf-8") == "photo"
    assert (dossier / "portraits" / "README.md").read_text(encoding="utf-8") == "à moi"


def test_image_indisponible_demonstration_et_refus(banc):
    racine, lancer, port = banc
    r = lancer(FAUX_PULL="non", ZELIJ_DIR="bureau")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "compose up -d --build" in (racine / "docker.log").read_text(encoding="utf-8").splitlines()       # construction sur place
    e = _env(racine / "bureau")
    assert "COMPOSE_FILE" not in e and e["FONDATEUR_EMAIL"] == ""

    (racine / "docker.log").unlink()
    r = lancer("--demo")
    assert r.returncode == 0, r.stdout + r.stderr
    assert (racine / "docker.log").read_text(encoding="utf-8").splitlines() == [      # « docker info », puis la démonstration seule
        "info", f"run --rm -p 127.0.0.1:{port}:8000 -e CORE_DEMO=1 -e APP_ORIGIN=http://localhost:{port} ghcr.io/zelij-ai/zelij-core:v{VERSION}"]

    assert lancer("--autre").returncode != 0
    assert lancer(ZELIJ_VERSION="main; rm -rf x").returncode != 0
    assert lancer(ZELIJ_EMAIL="a@b.example\nCORE_ENV=x", ZELIJ_DIR="b2").returncode != 0 and not (racine / "b2").exists()
    (racine / "ailleurs").mkdir()
    (racine / "ailleurs" / "docker-compose.yml").write_text("name: autre-chose\n", encoding="utf-8")
    assert lancer(ZELIJ_DIR="ailleurs").returncode != 0 and not (racine / "ailleurs" / ".env").exists()        # jamais dans le dossier d'un autre projet
    r = lancer(ZELIJ_DIR="b3", ZELIJ_ARCHIVE_URL=(racine / "absente.tar.gz").as_uri())
    assert r.returncode != 0 and not (racine / "b3" / ".env").exists()
    r = lancer(ZELIJ_DIR="b4", ZELIJ_PORT="9")                                                               # personne ne répond
    assert r.returncode != 0 and "docker compose logs core-app" in r.stderr
