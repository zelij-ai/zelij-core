"""Chaîne d'approvisionnement (0.10, engagement de SECURITY.md et audit du 26/10, CC-18) : ce qui entre dans l'image et dans
la CI est désigné par une empreinte, pas par une étiquette qu'un tiers peut déplacer. Les actions de CI par SHA de commit, les
images de base par digest, les dépendances Python par empreinte de fichier. Ces tests lisent le dépôt : ils cassent dès qu'une
étiquette flottante revient."""
import json
import re
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
NOTRE_IMAGE = "ghcr.io/zelij-ai/zelij-core"       # l'image que ce dépôt publie : suivie par étiquette de version, c'est voulu


def _lire(chemin: str) -> str:
    return (RACINE / chemin).read_text(encoding="utf-8")


def _normal(nom: str) -> str:
    return re.sub(r"[-_.]+", "-", nom.split("[")[0]).lower()


def _epingles(texte: str) -> dict[str, str]:
    """nom normalisé → version, pour chaque ligne « nom==version » d'un fichier de dépendances."""
    return {_normal(m.group(1)): m.group(2) for m in re.finditer(r"^([A-Za-z0-9][A-Za-z0-9._\[\],-]*)==([^\s\\;#]+)", texte, re.M)}


def test_actions_de_ci_figees_par_sha():
    flux = sorted((RACINE / ".github" / "workflows").glob("*.yml"))
    assert flux
    vues = 0
    for f in flux:
        for ligne in f.read_text(encoding="utf-8").splitlines():
            m = re.match(r"\s*(?:-\s*)?uses:\s*(\S+)", ligne)
            if not m:
                continue
            cible = m.group(1)
            if cible.startswith("./"):
                continue                                                # un flux de ce dépôt, pas une action tierce
            vues += 1
            assert re.fullmatch(r"[\w.-]+/[\w./-]+@[0-9a-f]{40}", cible), f"{f.name} : {cible} n'est pas figée par SHA de commit"
            assert re.search(r"#\s*v\d", ligne), f"{f.name} : {cible} sans la version en commentaire (Dependabot la tient à jour)"
    assert vues >= 6


def test_images_de_base_figees_par_digest():
    digest = re.compile(r"@sha256:[0-9a-f]{64}\b")
    references = []
    for ligne in _lire("Dockerfile").splitlines():
        if ligne.startswith("FROM "):
            references.append(("Dockerfile", ligne.split()[1]))
    for f in sorted(RACINE.glob("docker-compose*.yml")):
        for m in re.finditer(r"^\s*image:\s*(\S+)", f.read_text(encoding="utf-8"), re.M):
            references.append((f.name, m.group(1)))
    references.append((".devcontainer/devcontainer.json", json.loads(_lire(".devcontainer/devcontainer.json"))["image"]))
    for f in sorted((RACINE / ".github" / "workflows").glob("*.yml")):
        for m in re.finditer(r"\b(caddy|postgres|python|alpine|debian|ubuntu|node)(:[\w.-]+)?(@sha256:[0-9a-f]+)?(?=\s)", f.read_text(encoding="utf-8")):
            if m.group(2):                                              # une image nommée avec une étiquette dans une commande de la CI
                references.append((f.name, m.group(0)))
    tierces = [(f, r) for f, r in references if not r.startswith(NOTRE_IMAGE)]
    assert len(tierces) >= 5, tierces
    for fichier, ref in tierces:
        assert digest.search(ref), f"{fichier} : {ref} n'est pas figée par digest"
    assert any(r.startswith("python:3.13-slim@") for _, r in tierces) and any(r.startswith("postgres:16-alpine@") for _, r in tierces)


def test_le_verrou_suit_requirements_et_porte_une_empreinte_par_paquet():
    verrou = _lire("requirements-verrou.txt")
    figes = _epingles(verrou)
    directs = _epingles(_lire("requirements.txt"))
    assert len(directs) >= 9 and len(figes) > len(directs)              # le verrou porte aussi ce que les dépendances tirent
    for nom, version in directs.items():
        assert figes.get(nom) == version, f"{nom}=={version} absent du verrou : relancer scripts/verrouiller.sh"
    # les versions fixées pour les tests valent aussi dans le verrou : la CI et l'image tournent sur les mêmes paquets
    for nom, version in _epingles(_lire("requirements-dev.txt")).items():
        assert figes.get(nom, version) == version, nom
    blocs = re.split(r"\n(?=[A-Za-z0-9])", "\n".join(ligne for ligne in verrou.splitlines() if not ligne.startswith("#")).strip())
    assert len(blocs) == len(figes)
    for bloc in blocs:
        assert re.match(r"[A-Za-z0-9][A-Za-z0-9._-]*==\S+", bloc), bloc[:60]
        assert re.search(r"--hash=sha256:[0-9a-f]{64}", bloc), f"sans empreinte : {bloc[:60]}"
    assert ">=" not in verrou and "~=" not in verrou and " @ " not in verrou and "git+" not in verrou


def test_l_image_et_la_ci_installent_par_empreintes():
    docker = _lire("Dockerfile")
    assert "COPY requirements-verrou.txt ." in docker and "pip install --no-cache-dir --require-hashes -r requirements-verrou.txt" in docker
    assert "-r requirements.txt" not in docker                          # plus aucune installation sans empreinte dans l'image
    for ligne in docker.splitlines():
        if "pip install" in ligne and not ligne.lstrip().startswith("#"):
            assert "--require-hashes" in ligne, ligne
    ci = _lire(".github/workflows/ci.yml")
    assert "pip install --require-hashes -r requirements-verrou.txt" in ci
    assert "requirements-verrou.txt" in ci.split("pip-audit", 1)[1]      # les dépendances tirées par d'autres sont auditées aussi


def test_dependabot_tient_a_jour_ce_qui_est_fige():
    conf = _lire(".github/dependabot.yml")
    assert "package-ecosystem: github-actions" in conf and "package-ecosystem: docker" in conf and "interval: weekly" in conf


def test_script_de_verrou_lisible_par_sh():
    script = (RACINE / "scripts" / "verrouiller.sh").read_bytes()
    assert script.startswith(b"#!/bin/sh\n") and b"\r" not in script
    assert b"--generate-hashes" in script and b"requirements-verrou.txt" in script


def test_security_md_dit_ce_qui_est_fait():
    securite = _lire("SECURITY.md")
    assert "requirements-verrou.txt" in securite and "--require-hashes" in securite and "digest" in securite and "SHA" in securite
    assert "viennent en 0.10" not in securite                            # la promesse est tenue : elle se lit au présent
