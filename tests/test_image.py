"""L'image publiée (lot 1.4 de l'état des lieux du 03/11) : la démonstration démarre avec `-e CORE_DEMO=1` seul, la production
reste la valeur par défaut, le paquet du registre est relié au dépôt public, et chaque version se vérifie depuis un poste vierge."""
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
UNE_COMMANDE = "docker run --rm -p 127.0.0.1:8000:8000 -e CORE_DEMO=1 ghcr.io/zelij-ai/zelij-core"


def _lire(p: str) -> str:
    return (RACINE / p).read_text(encoding="utf-8")


def test_entree_demo_par_defaut_production_sinon():
    entree = (RACINE / "infra" / "entree.sh").read_bytes()
    assert b"\r" not in entree                                               # exécuté par sh dans l'image : fins de ligne Unix
    s = entree.decode("utf-8")
    assert s.startswith("#!/bin/sh\n") and "set -eu" in s
    assert 'if [ "${CORE_DEMO:-}" = "1" ]; then' in s
    for v in ('CORE_ENV="${CORE_ENV:-demo}"', 'DATABASE_URL="${DATABASE_URL:-sqlite:////tmp/demo.sqlite}"',
              'APP_ORIGIN="${APP_ORIGIN:-http://localhost:8000}"', 'SAUVEGARDES_DIR="${SAUVEGARDES_DIR:-/tmp/sauvegardes}"'):
        assert f"export {v}" in s, v                                           # une valeur donnée l'emporte toujours
    assert 'export CORE_ENV="${CORE_ENV:-production}"' in s                   # hors démonstration, production
    assert "python -m core.schema" in s and "exec uvicorn core.bureau.app:app" in s and "--proxy-headers --no-server-header" in s
    dockerfile = _lire("Dockerfile")
    assert "CORE_ENV=production" not in dockerfile                             # la valeur par défaut vit dans l'entrée, pas en dur
    assert "COPY --chown=core:core infra/entree.sh ./entree.sh" in dockerfile and 'CMD ["sh", "/srv/app/entree.sh"]' in dockerfile


def test_image_reliee_au_depot_public():
    dockerfile = _lire("Dockerfile")
    assert 'org.opencontainers.image.source="https://github.com/zelij-ai/zelij-core"' in dockerfile
    assert 'org.opencontainers.image.licenses="AGPL-3.0-only"' in dockerfile and "GNU AFFERO" in _lire("LICENSE")


def test_la_commande_du_readme_est_verifiee_par_la_ci_et_a_chaque_version():
    ci = _lire(".github/workflows/ci.yml")
    assert "-e CORE_DEMO=1 zelij-core:ci" in ci and "/demo/entrer" in ci and "--read-only" in ci
    rel = _lire(".github/workflows/release.yml")
    assert "verifier_depuis_un_poste_vierge:" in rel and "needs: publier" in rel
    assert "docker logout ghcr.io" in rel and "docker pull ghcr.io/${{ github.repository }}:${{ github.ref_name }}" in rel
    assert "-e CORE_DEMO=1 ghcr.io/${{ github.repository }}:${{ github.ref_name }}" in rel and "/demo/entrer" in rel


def test_readme_une_commande_dans_toutes_les_langues():
    readmes = sorted(RACINE.glob("README*.md"))
    assert len(readmes) >= 23
    for p in readmes:
        s = p.read_text(encoding="utf-8")
        assert f"```bash\n{UNE_COMMANDE}\n" in s, p.name                    # les traductions ajoutent les sources en commentaire
        assert "git clone https://github.com/zelij-ai/zelij-core.git && cd zelij-core\ncp .env.example .env" in s, p.name
    for guide in ("docs/INSTALLATION.md", "docs/INSTALLATION.en.md", "README.md", "README.fr.md"):
        assert UNE_COMMANDE in _lire(guide) and "docker-compose.demo.yml" in _lire(guide), guide
    assert "La démonstration en une commande" in _lire("CHANGELOG.md")
