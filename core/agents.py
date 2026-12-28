"""Fiches d'agents : un dossier par agent sous `agents/`, un fichier `agent.md` avec un en-tête (clé: valeur) et, en corps,
les consignes de l'agent en français. Pas de bibliothèque YAML : l'en-tête est volontairement simple.

Équipes de départ (0.10) : `EQUIPE=<métier>` dans `.env` ajoute aux consignes de chaque agent le complément de son métier,
lu dans `equipes/<métier>/<agent>.md`. Les quatre agents, leurs outils et leurs budgets ne changent pas : seul ce qu'ils savent
du métier change. Un fork écrit sa propre équipe dans `equipes/<son-nom>/` sans toucher aux fiches d'origine, et continue de
recevoir les mises à jour du noyau."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
DOSSIER_AGENTS = RACINE / "agents"
DOSSIER_EQUIPES = RACINE / "equipes"
_NOM_D_EQUIPE = re.compile(r"[a-z0-9][a-z0-9-]{1,39}")
CLASSES_MODELE = {"raisonnement": "claude-opus-5-5", "equilibre": "claude-sonnet-5-5", "rapide": "claude-haiku-5-5"}


@dataclass
class Fiche:
    id: str
    nom: str
    fonction: str
    classe_modele: str = "raisonnement"
    outils: list[str] = field(default_factory=list)
    budget_tours: int = 6
    consignes: str = ""
    chemin: str = ""
    couloir: str = ""            # couloir de l'aquarium (direction, croissance, finances, batir) ; déduit de l'identifiant sinon
    equipe: str = ""             # équipe de départ dont le complément a été ajouté aux consignes ; vide = agent généraliste

    @property
    def modele(self) -> str:
        """Le modèle vient de la classe de l'agent. Le fondateur peut le fixer par agent (MODELE_<ID>) ou par classe
        (MODELE_RAISONNEMENT, MODELE_EQUILIBRE, MODELE_RAPIDE) : c'est ainsi qu'on nomme les modèles d'un autre fournisseur."""
        force = os.environ.get("MODELE_" + re.sub(r"[^A-Z0-9]+", "_", self.id.upper()).strip("_"), "").strip()
        classe = self.classe_modele if self.classe_modele in CLASSES_MODELE else "raisonnement"
        return force or os.environ.get("MODELE_" + classe.upper(), "").strip() or CLASSES_MODELE[classe]

    @property
    def signature(self) -> str:
        return f"{self.nom} ({self.id}), {self.fonction}"


def _valeur(brut: str):
    brut = brut.strip()
    if brut.startswith("[") and brut.endswith("]"):
        return [x.strip().strip("'\"") for x in brut[1:-1].split(",") if x.strip()]
    if brut.isdigit():
        return int(brut)
    return brut.strip("'\"")


def lire_fiche(chemin: Path) -> Fiche:
    texte = chemin.read_text(encoding="utf-8")
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", texte, flags=re.S)
    if not m:
        raise ValueError(f"{chemin} : en-tête `---` absent")
    entete: dict = {}
    for ligne in m.group(1).splitlines():
        if ":" in ligne and not ligne.startswith("#"):
            k, v = ligne.split(":", 1)
            entete[k.strip()] = _valeur(v)
    for obligatoire in ("id", "nom", "fonction"):
        if not entete.get(obligatoire):
            raise ValueError(f"{chemin} : champ `{obligatoire}` manquant")
    return Fiche(id=str(entete["id"]), nom=str(entete["nom"]), fonction=str(entete["fonction"]),
                 classe_modele=str(entete.get("classe_modele", "raisonnement")), outils=list(entete.get("outils", []) or []),
                 budget_tours=int(entete.get("budget_tours", 6)), consignes=m.group(2).strip(), chemin=str(chemin), couloir=str(entete.get("couloir", "")))


def equipe_choisie() -> str:
    """L'équipe de départ choisie par le fondateur (`EQUIPE` dans `.env`). Vide : les quatre agents généralistes."""
    return os.environ.get("EQUIPE", "").strip().lower()


def equipes(dossier: Path | None = None) -> dict[str, dict]:
    """Les équipes de départ disponibles : {identifiant: {"nom", "pour", "agents": [identifiants complétés]}}."""
    dossier = dossier or DOSSIER_EQUIPES
    trouvees: dict[str, dict] = {}
    for fiche in sorted(dossier.glob("*/equipe.md")):
        m = re.match(r"^---\s*\n(.*?)\n---\s*\n", fiche.read_text(encoding="utf-8"), flags=re.S)
        entete = dict((k.strip(), v.strip()) for k, v in (ligne.split(":", 1) for ligne in (m.group(1).splitlines() if m else []) if ":" in ligne))
        nom = fiche.parent.name
        if not _NOM_D_EQUIPE.fullmatch(nom) or entete.get("id") != nom or not entete.get("nom"):
            raise ValueError(f"{fiche} : en-tête d'équipe invalide (id = nom du dossier, nom obligatoire)")
        trouvees[nom] = {"nom": entete["nom"], "pour": entete.get("pour", ""),
                         "agents": sorted(p.stem for p in fiche.parent.glob("*.md") if p.name != "equipe.md")}
    return trouvees


def charger(dossier: Path | None = None, *, equipe: str | None = None, dossier_equipes: Path | None = None) -> dict[str, Fiche]:
    """Les fiches des agents. Avec une équipe de départ (`EQUIPE`, ou l'argument), le complément de métier de chaque agent
    est ajouté à ses consignes. Une équipe inconnue est une erreur : mieux vaut un bureau qui refuse de charger qu'un
    fondateur qui croit ses agents formés à un métier qu'ils ignorent."""
    fiches: dict[str, Fiche] = {}
    for chemin in sorted((dossier or DOSSIER_AGENTS).glob("*/agent.md")):
        f = lire_fiche(chemin)
        if f.id in fiches:
            raise ValueError(f"identifiant d'agent en double : {f.id}")
        fiches[f.id] = f
    if dossier is None:
        from core import extensions

        for e in extensions.actives():       # les agents des modules signés et installés (0.11)
            fiches.setdefault(e.fiche.id, e.fiche)
    choisie = (equipe_choisie() if equipe is None and dossier is None else (equipe or "")).strip().lower()
    if not choisie:
        return fiches
    base = dossier_equipes or DOSSIER_EQUIPES
    if not _NOM_D_EQUIPE.fullmatch(choisie) or not (base / choisie / "equipe.md").is_file():
        connues = ", ".join(sorted(equipes(base))) or "aucune"
        raise ValueError(f"équipe de départ inconnue : {choisie!r} (EQUIPE dans .env ; disponibles : {connues})")
    for f in fiches.values():
        complement = base / choisie / f"{f.id}.md"
        if complement.is_file():
            f.consignes = f.consignes + "\n\n" + complement.read_text(encoding="utf-8").strip()
            f.equipe = choisie
    return fiches
