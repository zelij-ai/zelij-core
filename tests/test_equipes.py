"""Équipes de départ (0.10, « fork = votre entreprise ») : `EQUIPE=<métier>` apprend son métier aux quatre agents par un
complément de consignes, sans toucher à leurs outils, à leurs budgets ni aux règles de la maison. Un fork écrit la sienne à côté."""
import re
from pathlib import Path

import pytest

from core import agents

RACINE = Path(__file__).resolve().parents[1]
LIVREES = ("boutique", "cabinet", "media")
AGENTS = ("batisseur", "chef-de-cabinet", "croissance", "finances-clients")


def test_trois_equipes_livrees_chacune_complete_et_decrite():
    trouvees = agents.equipes()
    assert tuple(trouvees) == LIVREES
    for nom, e in trouvees.items():
        assert e["nom"] and e["pour"] and set(e["agents"]) <= set(AGENTS) and len(e["agents"]) >= 3, nom
        fiche = (RACINE / "equipes" / nom / "equipe.md").read_text(encoding="utf-8")
        for titre in ("## Pour qui", "## Ce que l'équipe fait la première semaine", "## Ce qu'elle ne fait pas"):
            assert titre in fiche, (nom, titre)
        for agent in e["agents"]:
            texte = (RACINE / "equipes" / nom / f"{agent}.md").read_text(encoding="utf-8")
            assert texte.startswith("## Dans ce métier : ") and 300 < len(texte) < 1500, (nom, agent)          # quelques règles, pas un roman
            assert not re.search(r"^---|^(outils|budget_tours|classe_modele)\s*:", texte, re.M), (nom, agent)   # un complément ne redéfinit rien


def test_sans_equipe_les_agents_restent_ceux_d_origine(monkeypatch):
    monkeypatch.delenv("EQUIPE", raising=False)
    origine = agents.charger()
    assert tuple(origine) == AGENTS and all(f.equipe == "" for f in origine.values())
    assert agents.equipe_choisie() == "" and {k: f.consignes for k, f in agents.charger(equipe="").items()} == {k: f.consignes for k, f in origine.items()}


@pytest.mark.parametrize("equipe", LIVREES)
def test_une_equipe_complete_les_consignes_sans_rien_changer_d_autre(monkeypatch, equipe):
    monkeypatch.delenv("EQUIPE", raising=False)
    origine = agents.charger()
    monkeypatch.setenv("EQUIPE", f"  {equipe.upper()} ")                    # tolérant sur la casse et les blancs
    formes = agents.charger()
    assert agents.equipe_choisie() == equipe and tuple(formes) == AGENTS
    for ident, f in formes.items():
        o = origine[ident]
        assert (f.nom, f.fonction, f.outils, f.budget_tours, f.classe_modele, f.signature) == (o.nom, o.fonction, o.outils, o.budget_tours, o.classe_modele, o.signature)
        if ident in agents.equipes()[equipe]["agents"]:
            assert f.equipe == equipe and f.consignes.startswith(o.consignes) and "## Dans ce métier : " in f.consignes[len(o.consignes):]
        else:
            assert f.equipe == "" and f.consignes == o.consignes          # un agent sans complément garde ses consignes d'origine


@pytest.mark.parametrize("mauvaise", ["inconnue", "../agents", "media/../../etc", "Média", "a", "x" * 41, "media.md", "-media"])
def test_une_equipe_inconnue_empeche_de_charger(monkeypatch, mauvaise):
    monkeypatch.setenv("EQUIPE", mauvaise)
    with pytest.raises(ValueError) as refus:
        agents.charger()
    assert "équipe de départ inconnue" in str(refus.value) and "boutique, cabinet, media" in str(refus.value)


def test_un_fork_ecrit_son_equipe_a_cote_du_noyau(tmp_path):
    equipe = tmp_path / "equipes" / "ma-boite"
    equipe.mkdir(parents=True)
    (equipe / "equipe.md").write_text("---\nid: ma-boite\nnom: Ma boîte\npour: moi\n---\n# Ma boîte\n", encoding="utf-8")
    (equipe / "croissance.md").write_text("## Dans ce métier : le mien\n- Règle du fork.\n", encoding="utf-8")
    assert agents.equipes(tmp_path / "equipes") == {"ma-boite": {"nom": "Ma boîte", "pour": "moi", "agents": ["croissance"]}}
    formes = agents.charger(equipe="ma-boite", dossier_equipes=tmp_path / "equipes")
    assert formes["croissance"].consignes.endswith("- Règle du fork.") and formes["croissance"].equipe == "ma-boite" and formes["batisseur"].equipe == ""
    (equipe / "equipe.md").write_text("---\nid: autre\nnom: X\n---\n", encoding="utf-8")                   # l'identifiant doit être le nom du dossier
    with pytest.raises(ValueError):
        agents.equipes(tmp_path / "equipes")
    # un dossier d'agents donné par un test ou un outil n'hérite pas du réglage du poste
    assert all(f.equipe == "" for f in agents.charger(RACINE / "agents").values())


def test_l_image_les_guides_et_le_journal_en_parlent():
    assert "COPY --chown=core:core equipes ./equipes" in (RACINE / "Dockerfile").read_text(encoding="utf-8")
    assert "\nEQUIPE=\n" in (RACINE / ".env.example").read_text(encoding="utf-8")
    fr, en = (RACINE / "README.fr.md").read_text(encoding="utf-8"), (RACINE / "README.md").read_text(encoding="utf-8")
    assert "## Fork = votre entreprise" in fr and "equipes/README.md" in fr and fr.index("## Fork = votre entreprise") < fr.index("## Essayer en une minute")
    assert "## Fork = your company" in en and "EQUIPE=media" in en
    guide = (RACINE / "equipes" / "README.md").read_text(encoding="utf-8")
    for nom in LIVREES:
        assert f"`EQUIPE={nom}`" in guide and f"({nom}/equipe.md)" in guide
    assert "## Écrire la vôtre" in guide and "Équipes de départ : fork = votre entreprise" in (RACINE / "CHANGELOG.md").read_text(encoding="utf-8")
