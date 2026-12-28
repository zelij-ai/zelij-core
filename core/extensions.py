"""Modules de type « agent » (0.11) : un agent de plus, ses outils, sa page et ses relevés planifiés.

Un module agent est un dossier déposé dans ZELIJ_MODULES_DIR : `pack.json` signé, `agent.md` (la fiche) et `<dossier>.py` (le
code). Il n'est chargé que si le fondateur l'a installé dans le bureau (Catalogue), ET que la signature de l'éditeur est valide,
ET que chaque fichier a l'empreinte signée. Un écart, et le module entier est ignoré : aucun code non signé n'est importé.

Contrat du code (tout est facultatif sauf ce que la fiche nomme) :
  OUTILS            {nom: définition}            outils offerts à l'agent, noms absents du noyau
  LECTURE_PRIVEE    (nom, …)                      outils qui lisent une donnée privée : la règle de sortie s'applique ensuite
  executer(nom, entree, ctx) -> str               exécution d'un outil ; ctx porte `c` et `org_id`
  SCHEMA            [sql, …]                      tables du module, « CREATE … IF NOT EXISTS » seulement
  TACHES            [{id, titre, heures, faire}]  faire(c, org_id) -> {resume, alerte?, envoyer?, muet?, instruction?}
  page(c, org_id) -> {intro, tableaux, formulaires}      des données ; le bureau écrit le HTML
  agir(c, org_id, action, champs, par) -> str     un geste du fondateur depuis la page ; ValueError = refus expliqué"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import logging
import os
import re
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import ModuleType

from core import agents, db, modules

logger = logging.getLogger("zelij-core.modules")
PAS_S = 60                       # le fil regarde une fois par minute ce qui est dû
_CHARGES: dict[str, ModuleType] = {}
_REGLAGES: dict = {"mail": None, "executeur": None, "ouvrir": None}


@dataclass
class Extension:
    manifeste: modules.Manifeste
    dossier: Path
    fiche: agents.Fiche
    code: ModuleType

    @property
    def outils(self) -> dict[str, dict]:
        return dict(getattr(self.code, "OUTILS", {}) or {})

    @property
    def taches(self) -> list[dict]:
        return list(getattr(self.code, "TACHES", []) or [])


def configurer(*, mail=None, executeur=None, ouvrir=None) -> None:
    """Le bureau donne ici sa façon d'écrire au fondateur, d'exécuter un agent et d'ouvrir une décision."""
    _REGLAGES.update(mail=mail, executeur=executeur, ouvrir=ouvrir)


def _installes() -> dict[str, str]:
    with db.connexion() as c:
        return {r["nom"]: r["version"] for r in c.lignes("SELECT nom, version FROM modules WHERE actif = 1 AND type = 'agent'")}


def _code(m: modules.Manifeste, dossier: Path) -> ModuleType:
    """Importe le code du module, une fois par contenu signé. L'appelant a déjà vérifié signature et empreintes."""
    cle = hashlib.sha256(m.charge_signee()).hexdigest()
    if cle in _CHARGES:
        return _CHARGES[cle]
    chemin = dossier / f"{dossier.name}.py"
    spec = importlib.util.spec_from_file_location(f"zelij_module_{dossier.name}_{cle[:8]}", chemin)
    if spec is None or spec.loader is None:
        raise ValueError(f"code du module introuvable : {chemin.name}")
    code = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(code)
    with db.connexion() as c:
        for sql in getattr(code, "SCHEMA", []) or []:
            c.executer(sql)
    _CHARGES[cle] = code
    return code


def relever() -> tuple[list[Extension], list[str]]:
    """(modules agents actifs, constats). Un module écarté est nommé avec la raison, et n'empêche pas les autres de charger."""
    from core.executeur import OUTILS

    racine = os.environ.get("ZELIJ_MODULES_DIR", "").strip()
    if not racine or not Path(racine).is_dir():
        return [], []
    installes = _installes()
    if not installes:
        return [], []
    actives: list[Extension] = []
    constats: list[str] = []
    pris = {f.id for f in (agents.lire_fiche(p) for p in agents.DOSSIER_AGENTS.glob("*/agent.md"))}
    noms_outils = set(OUTILS)
    for chemin in sorted(Path(racine).glob("*/pack.json")):
        dossier = chemin.parent
        try:
            m = modules.charger_manifeste(chemin)
            if m.type != "agent" or m.nom not in installes:
                continue
            if installes[m.nom] != m.version:
                raise ValueError(f"version déposée {m.version}, version installée {installes[m.nom]} : réinstallez le manifeste")
            if not modules.compatible(m) or not modules.verifier(m):
                raise ValueError("signature invalide ou interface incompatible")
            ecarts = modules.verifier_fichiers(m, dossier)
            if ecarts:
                raise ValueError("code différent du code signé : " + "; ".join(ecarts)[:200])
            fiche = agents.lire_fiche(dossier / "agent.md")
            if fiche.id in pris:
                raise ValueError(f"l'identifiant {fiche.id} est déjà pris")
            code = _code(m, dossier)
            propres = set(getattr(code, "OUTILS", {}) or {})
            if propres & noms_outils:
                raise ValueError("outil déjà défini : " + ", ".join(sorted(propres & noms_outils)))
        except Exception as exc:  # noqa: BLE001 — un module en défaut est écarté et nommé ; le bureau, lui, continue
            constats.append(f"{dossier.name} : {str(exc)[:240]}")
            logger.warning("module %s écarté : %s", dossier.name, str(exc)[:240])
            continue
        pris.add(fiche.id)
        noms_outils |= propres
        actives.append(Extension(m, dossier, fiche, code))
    return actives, constats


def actives() -> list[Extension]:
    return relever()[0]


def par_agent(agent_id: str) -> Extension | None:
    return next((e for e in actives() if e.fiche.id == agent_id), None)


def packs_actifs() -> set[str]:
    """Identifiants du catalogue couverts par un module actif : `agent-surveillance` occupe le poste « surveillance »."""
    return {e.manifeste.nom.removeprefix("agent-") for e in actives()}


def outils() -> dict[str, dict]:
    return {nom: d for e in actives() for nom, d in e.outils.items()}


def lecture_privee() -> set[str]:
    return {n for e in actives() for n in (getattr(e.code, "LECTURE_PRIVEE", ()) or ())}


def executer(nom: str, entree: dict, ctx: dict | None) -> str | None:
    """Exécute l'outil d'un module ; None si aucun module actif ne le définit."""
    for e in actives():
        if nom in e.outils:
            if not ctx or "c" not in ctx or "org_id" not in ctx:
                return "refus : registre inaccessible dans ce contexte"
            try:
                return str(e.code.executer(nom, entree, ctx))
            except ValueError as exc:
                return f"refus : {str(exc)[:300]}"
    return None


# ------------------------------------------------------------------ tâches planifiées

def _etat(c: db.Connexion, org_id: str, agent: str, tache: str) -> dict | None:
    return c.une("SELECT * FROM taches_modules WHERE org_id = ? AND agent = ? AND tache = ?", (org_id, agent, tache))


def etats(c: db.Connexion, org_id: str, e: Extension) -> list[dict]:
    out = []
    for t in e.taches:
        r = _etat(c, org_id, e.fiche.id, t["id"]) or {}
        out.append({"id": t["id"], "titre": t["titre"], "heures": t["heures"], "dernier": r.get("lance_le") or "", "etat": r.get("etat") or "jamais lancé", "resume": r.get("resume") or ""})
    return out


def _reserver(c: db.Connexion, org_id: str, agent: str, tache: dict, *, force: bool = False) -> bool:
    """Prend la tâche si elle est due. La mise à jour est conditionnelle : deux fils ne lancent pas la même."""
    maintenant = db.maintenant()
    r = _etat(c, org_id, agent, tache["id"])
    if r is None:
        c.executer("INSERT INTO taches_modules (id, org_id, agent, tache, lance_le, etat, resume) VALUES (?,?,?,?,?,?,?)",
                   (db.nouvel_id(), org_id, agent, tache["id"], maintenant, "en cours", ""))
        c.commit()
        return True
    limite = (datetime.now(timezone.utc) - timedelta(hours=float(tache["heures"]))).isoformat(timespec="seconds")
    if not force and r["lance_le"] > limite:
        return False
    n = c.executer("UPDATE taches_modules SET lance_le = ?, etat = 'en cours' WHERE id = ? AND lance_le = ?", (maintenant, r["id"], r["lance_le"]))
    c.commit()
    return n == 1


FORMAT_REPONSE = (
    '\n\nRéponds en JSON strict : {"decision_requise": true|false, "reponse": "ton compte rendu", "objectif": "…", "proposition": "…", "pourquoi_maintenant": "…", '
    '"options": ["…", "…"], "recommandation": "…", "risques": ["…"], "reversibilite": "reversible|partielle|irreversible", "plan": ["…"], "retour_arriere": ["…"], '
    '"impact_eur": 0, "tache": "ce que tu feras une fois la décision approuvée, ou vide"}. Sans décision, seuls `decision_requise` et `reponse` comptent.')


def _prevenir(c: db.Connexion, org_id: str, e: Extension, resume: str) -> None:
    """Une alerte de module : un e-mail au fondateur si l'envoi est réglé. Le texte vient de relevés, ses adresses sont neutralisées."""
    from core import poche

    if _REGLAGES["mail"] is None or not poche.email_configure():
        return
    for f in poche.fondateurs(c, org_id):
        try:
            _REGLAGES["mail"](f["email"], f"{e.fiche.fonction[:1].upper()}{e.fiche.fonction[1:]} : à lire", f"{poche.sans_liens(resume)[:3000]}\n\nLe détail est dans votre bureau : {poche._origine()}/modules/{e.fiche.id}\n\n{e.fiche.signature}")
        except Exception:  # noqa: BLE001 — un e-mail qui ne part pas ne perd pas le relevé
            logger.exception("alerte du module %s non envoyée", e.fiche.id)


def _faire_travailler(c: db.Connexion, org_id: str, e: Extension, tache: str, instruction: str) -> str:
    """Une tâche qui demande du jugement : l'agent la traite, et ouvre une décision s'il en faut une. Rien ne s'exécute d'office."""
    from core import gouvernance

    ex = _REGLAGES["executeur"]
    if ex is None:
        return ""
    res = ex().executer(c, org_id, e.fiche, tache=f"module-{tache}"[:60], instruction=instruction + FORMAT_REPONSE)
    sortie = res.get("sortie") or {}
    if res["statut"] != "terminee":
        return f"agent : {res['statut']} ({res.get('detail', '')[:160]})"
    if sortie.get("decision_requise"):
        paquet = gouvernance.depuis_sortie_agent(e.fiche.signature, sortie, execution_id=res["execution_id"], portee="module", provenance=res.get("provenance") or {})
        # Les tâches réservées au bureau (« publier: », « catalogue: ») et la désignation d'un autre agent ne s'écrivent pas ici.
        if re.match(r"\s*(publier|catalogue)\s*:", paquet.tache, flags=re.I):
            paquet.tache = ""
        paquet.agent_cible = e.fiche.id if paquet.tache else ""
        if not paquet.valider():
            (_REGLAGES["ouvrir"] or gouvernance.ouvrir)(c, org_id, paquet)
            return "décision ouverte : " + paquet.objectif[:160]
        return "décision incomplète, non ouverte : " + ", ".join(paquet.valider())
    return str(sortie.get("reponse") or "")[:600]


def lancer(c: db.Connexion, org_id: str, e: Extension, tache_id: str, *, force: bool = False) -> dict | None:
    """Lance une tâche si elle est due (ou si `force`). Rend son compte rendu, None si rien n'était à faire."""
    from core.gouvernance import journaliser

    t = next((x for x in e.taches if x["id"] == tache_id), None)
    if t is None or not _reserver(c, org_id, e.fiche.id, t, force=force):
        return None
    try:
        res = t["faire"](c, org_id) or {}
        resume, etat = str(res.get("resume") or "fait"), "alerte" if res.get("alerte") else "fait"
        c.commit()
        if res.get("instruction"):
            suite = _faire_travailler(c, org_id, e, tache_id, str(res["instruction"]))
            resume = f"{resume} — {suite}" if suite else resume
    except Exception as exc:  # noqa: BLE001 — un relevé en échec se dit, il n'arrête ni le fil ni le bureau
        c.rollback()
        logger.exception("tâche %s du module %s en échec", tache_id, e.fiche.id)
        res, resume, etat = {}, f"échec : {type(exc).__name__}: {str(exc)[:200]}", "échec"
    c.executer("UPDATE taches_modules SET etat = ?, resume = ? WHERE org_id = ? AND agent = ? AND tache = ?", (etat, resume[:1000], org_id, e.fiche.id, tache_id))
    if etat != "fait" or not res.get("muet"):
        journaliser(c, org_id, e.fiche.signature, f"module.{tache_id}"[:60], e.fiche.id, resume)
    c.commit()
    if etat == "alerte" or res.get("envoyer"):
        _prevenir(c, org_id, e, resume)
    return {"etat": etat, "resume": resume}


def tour() -> int:
    """Un passage : chaque tâche due de chaque module, pour l'organisation qui l'a installé. Rend le nombre de tâches faites."""
    faites = 0
    for e in actives():
        with db.connexion() as c:
            for r in c.lignes("SELECT DISTINCT org_id FROM modules WHERE actif = 1 AND nom = ?", (e.manifeste.nom,)):
                for t in e.taches:
                    faites += 1 if lancer(c, r["org_id"], e, t["id"]) else 0
    return faites


def _boucle(arret: threading.Event) -> None:
    while not arret.wait(PAS_S):
        try:
            tour()
        except Exception:  # noqa: BLE001 — le fil survit à tout ; la prochaine minute réessaie
            logger.exception("tour des modules en échec")


def demarrer_fil() -> threading.Thread | None:
    """Un seul fil, jamais en démonstration, seulement si un dossier de modules est réglé."""
    from core import demo

    if demo.actif() or not os.environ.get("ZELIJ_MODULES_DIR", "").strip() or getattr(demarrer_fil, "_lance", False):
        return None
    arret = threading.Event()
    t = threading.Thread(target=_boucle, args=(arret,), name="modules-agents", daemon=True)
    t.start()
    demarrer_fil._lance, demarrer_fil._arret = True, arret  # type: ignore[attr-defined]
    return t


def court(d) -> str:
    """JSON compact pour la réponse d'un outil, plafonné comme les autres lectures."""
    return json.dumps(d, ensure_ascii=False, default=str)[:20000]
