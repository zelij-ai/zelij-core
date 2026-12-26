"""Zelij Core sur AWS (lot A) : `scripts/preparer-ec2.sh` prépare une instance Amazon Linux 2023 (Docker, plugin Compose
vérifié par empreinte, groupe docker, fichier d'échange), et `docs/AWS.md` donne les réglages qui restent à la main."""
import hashlib
import os
import re
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
SCRIPT = RACINE / "scripts" / "preparer-ec2.sh"


def _lire(nom: str) -> str:
    return (RACINE / nom).read_text(encoding="utf-8")


# ---------------------------------------------------------------- le script, lu

def test_script_lisible_et_prudent():
    brut = SCRIPT.read_bytes()
    assert b"\r" not in brut and brut.startswith(b"#!/bin/sh\n")
    s = brut.decode("utf-8")
    assert "set -eu" in s
    # le plugin Compose : une version fixée, une empreinte par architecture, vérifiée avant toute installation
    assert re.search(r'^COMPOSE_VERSION="v\d+\.\d+\.\d+"$', s, re.M)
    for archi in ("x86_64", "aarch64"):
        assert re.search(rf'^COMPOSE_SHA256_{archi}="[0-9a-f]{{64}}"$', s, re.M)
    assert s.index("sha256sum -c") < s.index('install -m 0755')
    assert "ZELIJ_COMPOSE_VERSION et ZELIJ_COMPOSE_SHA256 vont ensemble" in s          # pas d'autre version sans son empreinte
    # il ne touche pas au compte AWS, ne lit aucune clé, et ne demande pas sudo en douce
    for interdit in ("aws ", "AWS_SECRET", "AWS_ACCESS", "sudo dnf", "sudo systemctl", "chmod 777", "0.0.0.0"):
        assert interdit not in s, interdit
    assert not re.search(r"\|\s*(sh|bash)\b", s.replace("installer.sh | sh", ""))        # rien de téléchargé n'est exécuté à la volée
    assert "meta-data" not in s and "/latest/api/token" not in s                 # il n'interroge pas les métadonnées de l'instance


def test_guides_aws():
    for guide, ancres in (("docs/AWS.md", ("Amazon Linux 2023", "adresse IP élastique", "Amazon SES", "docs/INSTALLATION.md")),
                          ("docs/AWS.en.md", ("Amazon Linux 2023", "Elastic IP", "Amazon SES", "docs/INSTALLATION.en.md"))):
        texte = _lire(guide)
        assert "scripts/preparer-ec2.sh" in texte and "sudo sh preparer-ec2.sh" in texte and "scripts/installer.sh | sh" in texte
        for ancre in ancres:
            assert ancre in texte, f"{guide} : {ancre}"
        # les réglages qui ouvrent la machine sont dits tels quels : 80 et 443 à tous, 22 à une seule adresse
        assert "--port 443" in texte and "--port 80" in texte and "/32" in texte
        assert "docker-compose.tls.yml" in texte and "CORE_DOMAINE" in texte and "SMTP_HOST=email-smtp." in texte
        assert "arn:aws:automate:" in texte and ":ec2:stop" in texte
        # aucune clé ni identifiant réel dans un guide
        assert not re.search(r"AKIA[0-9A-Z]{16}", texte) and not re.search(r"\bi-[0-9a-f]{17}\b", texte)
    assert "docs/AWS.md" in _lire("docs/INSTALLATION.md") and "docs/AWS.en.md" in _lire("docs/INSTALLATION.en.md")
    assert "preparer-ec2.sh" in _lire("CHANGELOG.md")


# ---------------------------------------------------------------- le script, exécuté sur une fausse instance

FAUX = """#!/bin/sh
echo "{nom} $*" >> "$JOURNAL"
exit 0
"""
FAUX_ID = """#!/bin/sh
if [ "${1:-}" = "-u" ]; then echo "${FAUX_UID:-0}"; exit 0; fi
[ "${1:-}" = "${FAUX_COMPTE:-ec2-user}" ]
"""
OUTILS = ("sh", "sed", "head", "uname", "mktemp", "curl", "sha256sum", "mkdir", "install", "dd", "chmod", "grep", "cat", "rm")


@pytest.fixture
def instance(tmp_path):
    if sys.platform == "win32" or not all(shutil.which(x) for x in OUTILS):
        pytest.skip("le script de préparation s'exécute sur un système Unix")
    # PATH réduit : les outils de base et nos faux, sans le docker de la machine d'essai
    outils = tmp_path / "bin"
    outils.mkdir()
    for nom in OUTILS:
        (outils / nom).symlink_to(shutil.which(nom))
    for nom, corps in (("dnf", FAUX), ("systemctl", FAUX), ("usermod", FAUX), ("mkswap", FAUX), ("swapon", FAUX), ("id", FAUX_ID)):
        f = outils / nom
        f.write_text(corps.replace("{nom}", nom), encoding="utf-8", newline="\n")
        f.chmod(f.stat().st_mode | stat.S_IXUSR)
    racine = tmp_path / "racine"
    (racine / "etc").mkdir(parents=True)
    (racine / "etc" / "os-release").write_text('NAME="Amazon Linux"\nVERSION_ID="2023"\nID="amzn"\n', encoding="utf-8")
    (racine / "etc" / "fstab").write_text("UUID=abc / xfs defaults 1 1\n", encoding="utf-8")
    compose = tmp_path / "docker-compose-linux"
    compose.write_bytes(b"#!/bin/sh\necho faux compose\n")
    env = {"PATH": str(outils), "JOURNAL": str(tmp_path / "journal"), "LANG": "fr_FR.UTF-8", "HOME": str(tmp_path),
           "ZELIJ_RACINE": str(racine), "ZELIJ_SWAP_MO": "1", "ZELIJ_COMPOSE_URL": compose.as_uri(),
           "ZELIJ_COMPOSE_VERSION": "v9.9.9", "ZELIJ_COMPOSE_SHA256": hashlib.sha256(compose.read_bytes()).hexdigest()}

    def lancer(*arguments, sans=(), **reglages):
        e = {k: v for k, v in {**env, **reglages}.items() if k not in sans}
        return subprocess.run([shutil.which("sh"), str(SCRIPT), *arguments], cwd=tmp_path, env=e, capture_output=True, text=True, timeout=120)

    def journal() -> str:
        f = tmp_path / "journal"
        return f.read_text(encoding="utf-8") if f.exists() else ""

    return racine, lancer, journal


def test_instance_neuve_puis_relance(instance):
    racine, lancer, journal = instance
    r = lancer()
    assert r.returncode == 0, r.stderr
    j = journal()
    assert "dnf install -y docker" in j and "systemctl enable --now docker" in j and "usermod -aG docker ec2-user" in j
    plugin = racine / "usr/local/lib/docker/cli-plugins/docker-compose"
    assert plugin.read_bytes().startswith(b"#!/bin/sh") and os.access(plugin, os.X_OK)
    echange = racine / "swapfile"
    assert echange.stat().st_size == 1024 * 1024 and stat.S_IMODE(echange.stat().st_mode) == 0o600
    assert "mkswap" in j and "swapon" in j
    assert (racine / "etc/fstab").read_text(encoding="utf-8").count("/swapfile none swap sw 0 0") == 1
    assert "installer.sh | sh" in r.stdout and "docs/AWS.md" in r.stdout
    # relancé : le fichier d'échange et fstab ne bougent pas
    r = lancer()
    assert r.returncode == 0, r.stderr
    assert "existe déjà" in r.stdout and (racine / "etc/fstab").read_text(encoding="utf-8").count("/swapfile") == 1
    assert journal().count("mkswap") == 1


def test_empreinte_fausse_rien_n_est_installe(instance):
    racine, lancer, journal = instance
    r = lancer(ZELIJ_COMPOSE_SHA256="0" * 64)
    assert r.returncode != 0 and "empreinte" in r.stderr
    assert not (racine / "usr/local/lib/docker/cli-plugins/docker-compose").exists()
    assert "usermod" not in journal() and not (racine / "swapfile").exists()       # arrêt net : la suite n'a pas tourné
    # l'empreinte du script ne vaut que pour la version du script : un autre fichier est refusé de la même façon
    r = lancer(sans=("ZELIJ_COMPOSE_VERSION", "ZELIJ_COMPOSE_SHA256"))
    assert r.returncode != 0 and "empreinte" in r.stderr
    # une autre version sans son empreinte : refusée avant tout téléchargement
    r = lancer(sans=("ZELIJ_COMPOSE_SHA256",))
    assert r.returncode != 0 and "vont ensemble" in r.stderr


def test_refus_hors_amazon_linux_et_sans_sudo(instance):
    racine, lancer, journal = instance
    r = lancer(FAUX_UID="1000")
    assert r.returncode != 0 and "sudo" in r.stderr and journal() == ""
    (racine / "etc" / "os-release").write_text('ID=ubuntu\nVERSION_ID="24.04"\n', encoding="utf-8")
    r = lancer()
    assert r.returncode != 0 and "Amazon Linux 2023" in r.stderr and journal() == ""
    r = lancer("--tout-ouvrir")
    assert r.returncode != 0 and "option inconnue" in r.stderr


def test_sans_fichier_d_echange_et_compte_absent(instance):
    racine, lancer, journal = instance
    r = lancer(ZELIJ_SWAP_MO="0", ZELIJ_UTILISATEUR="personne")
    assert r.returncode == 0, r.stderr
    assert not (racine / "swapfile").exists() and "mkswap" not in journal() and "usermod" not in journal()
    assert "n'existe pas" in r.stdout
