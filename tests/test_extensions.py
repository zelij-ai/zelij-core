"""Modules de type « agent » (0.11) : rien ne se charge sans installation, signature et empreintes ; un module en défaut est
écarté sans gêner le bureau ; l'agent, ses outils, sa page et ses relevés planifiés fonctionnent ; un relevé dû part une fois."""
import json
from types import SimpleNamespace

import pytest

from core import agents, db, extensions, gouvernance, modules
from core.executeur import Executeur
import test_bureau

_connecter, _mails = test_bureau._connecter, test_bureau._mails      # connexion par lien, e-mails coupés

FICHE = "---\nid: essai\nnom: Zoé Martin\nfonction: responsable des essais\noutils: [essai_lire, essai_absent]\nbudget_tours: 3\n---\n\n# Essai\nTu essaies.\n"
CODE = '''
SCHEMA = ["CREATE TABLE IF NOT EXISTS essai_notes (id TEXT PRIMARY KEY, org_id TEXT NOT NULL, texte TEXT NOT NULL)"]
OUTILS = {"essai_lire": {"name": "essai_lire", "description": "d", "input_schema": {"type": "object", "properties": {}}}}
LECTURE_PRIVEE = ("essai_lire",)
APPELS = []
def executer(nom, entree, ctx):
    return "notes : " + str(len(ctx["c"].lignes("SELECT id FROM essai_notes WHERE org_id = ?", (ctx["org_id"],))))
def faire(c, org_id):
    APPELS.append(org_id)
    return {"resume": "relevé d'essai", "alerte": True, "instruction": "Regarde."}
def casser(c, org_id):
    raise RuntimeError("panne d'essai")
TACHES = [{"id": "releve", "titre": "Relevé", "heures": 24, "faire": faire}, {"id": "casse", "titre": "Cassé", "heures": 24, "faire": casser}]
def page(c, org_id):
    notes = c.lignes("SELECT id, texte FROM essai_notes WHERE org_id = ?", (org_id,))
    return {"intro": "i", "tableaux": [{"titre": "Notes", "colonnes": ["Texte"], "gestes": [{"id": "retirer", "titre": "Retirer"}], "lignes": [{"ref": n["id"], "gestes": ["retirer"], "cases": [n["texte"]]} for n in notes]}],
            "formulaires": [{"id": "noter", "titre": "Noter", "bouton": "Noter", "champs": [{"nom": "texte", "titre": "Texte"}]}]}
def agir(c, org_id, action, champs, par):
    from core import db
    if action != "noter" or not champs.get("texte"):
        raise ValueError("geste refusé")
    c.executer("INSERT INTO essai_notes (id, org_id, texte) VALUES (?,?,?)", (db.nouvel_id(), org_id, champs["texte"]))
    return "noté"
'''


def _signer(dossier, cle, nom="agent-essai"):
    d = {"nom": nom, "version": "1.0.0", "type": "agent", "interface": "1.0", "fournisseur": "zelij.ai", "description": "d", "fichiers": modules.empreintes_dossier(dossier), "signature": ""}
    (dossier / "pack.json").write_text(json.dumps(d), encoding="utf-8")
    d["signature"] = modules.signer(modules.charger_manifeste(dossier / "pack.json"), cle)
    (dossier / "pack.json").write_text(json.dumps(d), encoding="utf-8")


@pytest.fixture
def depot(monkeypatch, tmp_path):
    cle, pub = modules.generer_cles()
    dossier = tmp_path / "agent_essai"
    dossier.mkdir()
    (dossier / "agent.md").write_text(FICHE, encoding="utf-8")
    (dossier / "agent_essai.py").write_text(CODE, encoding="utf-8")
    _signer(dossier, cle)
    monkeypatch.setenv("ZELIJ_MODULES_DIR", str(tmp_path))
    monkeypatch.setenv("ZELIJ_CLE_PUBLIQUE", pub)
    yield SimpleNamespace(dossier=dossier, cle=cle)
    with db.connexion() as c:
        c.executer("UPDATE modules SET actif = 0 WHERE nom = 'agent-essai'")


def _installer(client, depot):
    return client.post("/modules/installer", files={"manifeste": ("pack.json", (depot.dossier / "pack.json").read_bytes(), "application/json")}).headers["location"]


def _org(email):
    with db.connexion() as c:
        return c.une("SELECT org_id FROM utilisateurs WHERE email = ?", (email,))["org_id"]


def test_rien_ne_charge_sans_installation_puis_agent_page_et_geste(depot):
    cl = _connecter("module1@exemple.fr")
    assert "essai" not in agents.charger() and cl.get("/modules/essai").headers["location"] == "/catalogue"
    assert _installer(cl, depot).endswith("m=module")
    f = agents.charger()["essai"]
    assert f.nom == "Zoé Martin" and set(agents.charger()) >= {"chef-de-cabinet", "croissance", "essai"}
    assert "/modules/essai" in cl.get("/catalogue").text
    assert cl.post("/modules/essai/noter", data={"texte": "<b>bonjour</b>"}).headers["location"].endswith("m=module_geste")
    page = cl.get("/modules/essai").text
    assert "&lt;b&gt;bonjour" in page and "<b>bonjour" not in page and "Retirer" in page and "Lancer maintenant" in page
    assert cl.post("/modules/essai/noter", data={}).headers["location"].endswith("m=module_geste_refus")
    cl.headers.pop("x-csrf-token")
    assert cl.post("/modules/essai/noter", data={"texte": "x"}).status_code == 403


def test_code_modifie_ajoute_ou_non_signe_ecarte(depot):
    cl = _connecter("module2@exemple.fr")
    _installer(cl, depot)
    assert "essai" in agents.charger()
    (depot.dossier / "agent_essai.py").write_text(CODE + "\nAUTRE = 1\n", encoding="utf-8")
    actives, constats = extensions.relever()
    assert actives == [] and "code différent du code signé" in constats[0] and "essai" not in agents.charger()
    assert _installer(cl, depot).endswith("m=module_refus")
    (depot.dossier / "agent_essai.py").write_text(CODE, encoding="utf-8")
    assert "essai" in agents.charger()
    (depot.dossier / "en_trop.py").write_text("x = 1", encoding="utf-8")
    assert "essai" not in agents.charger()
    (depot.dossier / "en_trop.py").unlink()
    autre, _ = modules.generer_cles()
    _signer(depot.dossier, autre)
    assert "essai" not in agents.charger() and cl.get("/bureau").status_code == 200


def test_installation_refusee_sans_dossier_et_identifiant_ou_outil_deja_pris(depot, monkeypatch, tmp_path):
    cl = _connecter("module3@exemple.fr")
    monkeypatch.setenv("ZELIJ_MODULES_DIR", str(tmp_path / "vide"))
    assert _installer(cl, depot).endswith("m=module_refus")
    monkeypatch.setenv("ZELIJ_MODULES_DIR", str(tmp_path))
    for quoi, avant, apres in (("agent.md", "id: essai", "id: batisseur"), ("agent_essai.py", '"essai_lire": {', '"depot_lire": {}, "essai_lire": {')):
        p = depot.dossier / quoi
        origine = p.read_text(encoding="utf-8")
        p.write_text(origine.replace(avant, apres, 1), encoding="utf-8")
        _signer(depot.dossier, depot.cle)
        _installer(cl, depot)
        actives, constats = extensions.relever()
        assert actives == [] and ("déjà pris" in constats[0] or "outil déjà défini" in constats[0])
        assert agents.charger()["batisseur"].nom != "Zoé Martin"
        p.write_text(origine, encoding="utf-8")


def _modele(*textes):
    tours = list(textes)

    def appel(**kw):
        appel.recus.append(kw)
        t = tours.pop(0)
        bloc = SimpleNamespace(type="tool_use", name=t[1:], input={}, id="1") if t.startswith("@") else SimpleNamespace(type="text", text=t)
        return SimpleNamespace(content=[bloc], stop_reason="tool_use" if t.startswith("@") else "end_turn", usage=SimpleNamespace(input_tokens=1, output_tokens=1, cache_read_input_tokens=0))
    appel.recus = []
    return appel


def test_outil_du_module_execute_et_lecture_privee_ferme_la_sortie(depot):
    _installer(_connecter("module4@exemple.fr"), depot)
    org = _org("module4@exemple.fr")
    appel = _modele("@essai_lire", '{"reponse": "ok"}')
    with db.connexion() as c:
        res = Executeur(appel).executer(c, org, agents.charger()["essai"], tache="t", instruction="i")
    assert res["statut"] == "terminee" and res["outils"][0]["resultat"] == "notes : 0"
    assert [o["name"] for o in appel.recus[0]["tools"]] == ["essai_lire"]
    assert extensions.lecture_privee() == {"essai_lire"}


def test_relevé_du_part_une_fois_ouvre_une_decision_et_previent(depot, monkeypatch):
    _installer(_connecter("module5@exemple.fr"), depot)
    org = _org("module5@exemple.fr")
    mails = []
    decision = {"decision_requise": True, "objectif": "Changer", "proposition": "p", "options": ["a", "b"], "recommandation": "a", "tache": "publier:abc", "agent_cible": "batisseur"}
    monkeypatch.setattr(extensions, "_REGLAGES", {"mail": lambda *a: mails.append(a), "executeur": lambda: Executeur(_modele(json.dumps(decision))), "ouvrir": gouvernance.ouvrir})
    monkeypatch.setenv("SMTP_HOST", "smtp.test")
    from core import poche

    monkeypatch.setattr(poche, "email_configure", lambda: True)
    assert extensions.tour() == 2 and extensions.tour() == 0            # la seconde fois, rien n'est dû
    with db.connexion() as c:
        d = gouvernance.en_attente(c, org)[0]
        assert d["objectif"] == "Changer" and d["tache"] == "" and d["agent_cible"] == ""      # tâche réservée au bureau : retirée
        etats = {t["id"]: t for t in extensions.etats(c, org, extensions.par_agent("essai"))}
    assert etats["releve"]["etat"] == "alerte" and "décision ouverte" in etats["releve"]["resume"]
    assert etats["casse"]["etat"] == "échec" and "panne d'essai" in etats["casse"]["resume"]
    assert [m[0] for m in mails] == ["module5@exemple.fr"] and "relevé d'essai" in mails[0][2]


def test_poste_pourvu_quitte_les_postes_libres(depot):
    from core import aquarium

    cl = _connecter("module6@exemple.fr")
    _installer(cl, depot)
    with db.connexion() as c:
        libres = {p["id"] for p in aquarium.etat(c, _org("module6@exemple.fr"), agents.charger())["postes_libres"]}
    assert "surveillance" in libres and extensions.packs_actifs() == {"essai"}


def test_robots(monkeypatch):
    from core import reseau

    reponses = {"https://a.test/robots.txt": (200, "User-agent: *\nDisallow: /prive", ""), "https://b.test/robots.txt": (404, "", ""), "https://c.test/robots.txt": (0, "", "injoignable")}
    monkeypatch.setattr(reseau, "lire", lambda u, **k: reponses[u])
    assert reseau.robots_permet("https://a.test/x") and not reseau.robots_permet("https://a.test/prive/1")
    assert reseau.robots_permet("https://b.test/x") and not reseau.robots_permet("https://c.test/x")
