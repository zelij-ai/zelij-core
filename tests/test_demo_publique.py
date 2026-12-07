"""Démonstration publique (`CORE_DEMO=1` + `CORE_DEMO_PUBLIQUE=1`) : la démonstration ouverte à des inconnus sur une adresse
publique. Chaque visiteur a son bac à sable, effacé au bout d'une heure ; ce qui écrit hors du bac est fermé ; rien ne
change pour la démonstration locale ni pour une installation réelle."""
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import core.bureau.app as bureau
import core.bureau.connexion as cx
from core import db, demo, passerelle, poche
from core.executeur import Executeur

RACINE = Path(__file__).resolve().parents[1]
TOUTES = demo.TABLES_PAR_ORGANISATION + ("organisations",)


def _vider():
    with db.connexion() as c:
        for t in TOUTES:
            c.executer(f"DELETE FROM {t}")


def _monter(monkeypatch, *, publique: bool):
    _vider()
    poche._demandes.clear()
    monkeypatch.setenv("CORE_DEMO", "1")
    monkeypatch.delenv("CORE_ENV", raising=False)
    if publique:
        monkeypatch.setenv("CORE_DEMO_PUBLIQUE", "1")
    else:
        monkeypatch.delenv("CORE_DEMO_PUBLIQUE", raising=False)
    monkeypatch.setattr(cx, "UNE_SEULE_ORGANISATION", True)
    appels_reels: list = []
    monkeypatch.setattr(passerelle, "appeler", lambda **k: appels_reels.append(k))          # tout appel au vrai modèle serait une faute
    monkeypatch.setattr(cx, "envoyer_mail", lambda *a: True)
    demo.demarrer(bureau.app)
    return appels_reels


@pytest.fixture
def publique(monkeypatch):
    appels = _monter(monkeypatch, publique=True)
    yield appels
    bureau.app.state.executeur = Executeur()
    _vider()
    poche._demandes.clear()


@pytest.fixture
def locale(monkeypatch):
    appels = _monter(monkeypatch, publique=False)
    yield appels
    bureau.app.state.executeur = Executeur()
    _vider()
    poche._demandes.clear()


def _entrer():
    c = TestClient(bureau.app, follow_redirects=False)
    r = c.post("/demo/entrer")
    assert r.status_code == 303 and r.headers["location"] == "/bureau" and cx.COOKIE in c.cookies, r.headers.get("location")
    c.headers["origin"] = "http://testserver"
    c.headers["x-csrf-token"] = cx.jeton_csrf(cx.lire_session(c.cookies[cx.COOKIE]))
    return c


def _organisations() -> int:
    with db.connexion() as c:
        return int(c.une("SELECT COUNT(*) AS n FROM organisations")["n"])


def _org_de(client) -> str:
    uid = cx.lire_session(client.cookies[cx.COOKIE])
    uid = uid[0] if isinstance(uid, (tuple, list)) else uid
    with db.connexion() as c:
        return c.une("SELECT org_id FROM utilisateurs WHERE id = ?", (uid,))["org_id"]


# ---------------------------------------------------------------- un bac par visiteur

def test_chaque_visiteur_a_son_bac_et_ne_voit_pas_celui_d_un_autre(publique):
    assert _organisations() == 0                                              # pas d'entreprise commune au démarrage
    alice, bruno = _entrer(), _entrer()
    assert _organisations() == 2 and _org_de(alice) != _org_de(bruno)
    for visiteur in (alice, bruno):                                           # chacun a le bureau complet de la démonstration
        page = visiteur.get("/bureau").text
        assert "Atelier Nord · démo" in page and page.count('class="decision"') == 3
    assert alice.post("/demande", data={"texte": "Bonjour, que sais-tu faire ? marqueur-alice-7391"}).headers["location"].endswith("m=demande")
    assert alice.post("/finances/charges", data={"date": "2026-11-02", "libelle": "Charge d'Alice 7391", "montant_eur": "12", "categorie": "hebergement",
                                                  "periodicite": "mensuelle"}).status_code == 303
    with db.connexion() as c:
        a, b = _org_de(alice), _org_de(bruno)
        assert c.une("SELECT COUNT(*) AS n FROM journal WHERE org_id = ? AND detail LIKE '%marqueur-alice-7391%'", (a,))["n"] == 1
        assert c.une("SELECT COUNT(*) AS n FROM journal WHERE org_id = ? AND detail LIKE '%marqueur-alice-7391%'", (b,))["n"] == 0
        assert c.une("SELECT COUNT(*) AS n FROM executions WHERE org_id = ?", (a,))["n"] == c.une("SELECT COUNT(*) AS n FROM executions WHERE org_id = ?", (b,))["n"] + 1
    for chemin in ("/bureau", "/finances", "/contacts", "/publications"):
        assert "7391" not in bruno.get(chemin).text, chemin
    assert not publique                                                       # aucun appel au vrai modèle


def test_un_bac_s_efface_au_bout_d_une_heure_et_seulement_lui(publique):
    alice, bruno = _entrer(), _entrer()
    a, b = _org_de(alice), _org_de(bruno)
    with db.connexion() as c:
        vieux = (datetime.now(timezone.utc) - timedelta(minutes=demo.DUREE_BAC_MIN + 5)).isoformat(timespec="seconds")
        c.executer("UPDATE utilisateurs SET derniere_connexion = ? WHERE org_id = ?", (vieux, a))
    assert demo.purger_bacs() == 1 and demo.purger_bacs() == 0
    with db.connexion() as c:
        for table in demo.TABLES_PAR_ORGANISATION:
            assert c.une(f"SELECT COUNT(*) AS n FROM {table} WHERE org_id = ?", (a,))["n"] == 0, table
        assert c.une("SELECT COUNT(*) AS n FROM organisations WHERE id = ?", (a,))["n"] == 0
        assert c.une("SELECT COUNT(*) AS n FROM decisions WHERE org_id = ?", (b,))["n"] >= 5          # le bac de Bruno est intact
    assert alice.get("/bureau").headers["location"].startswith("/connexion")                        # sa session ne mène plus nulle part
    assert bruno.get("/bureau").status_code == 200
    # une nouvelle entrée purge d'elle-même les bacs périmés
    with db.connexion() as c:
        c.executer("UPDATE utilisateurs SET derniere_connexion = ? WHERE org_id = ?", (vieux, b))
    _entrer()
    assert _organisations() == 1 and bruno.get("/bureau").status_code == 303


def test_plafond_de_bacs_et_frein_par_adresse(publique, monkeypatch):
    monkeypatch.setattr(demo, "BACS_MAX", 2)
    _entrer(), _entrer()
    plein = TestClient(bureau.app, follow_redirects=False).post("/demo/entrer")
    assert plein.headers["location"] == "/connexion?m=demo_plein" and cx.COOKIE not in plein.cookies and _organisations() == 2
    assert "très demandée" in TestClient(bureau.app).get("/connexion?m=demo_plein").text
    monkeypatch.setattr(demo, "BACS_MAX", 150)
    monkeypatch.setattr(demo, "ENTREES_PAR_IP", (2, 900))
    poche._demandes.clear()
    _entrer(), _entrer()
    freine = TestClient(bureau.app, follow_redirects=False).post("/demo/entrer")
    assert freine.headers["location"] == "/connexion?m=demo_frein" and _organisations() == 4
    assert demo.ENTREES_PAR_IP == (2, 900) and demo.DUREE_BAC_MIN == 60


# ---------------------------------------------------------------- ce qui est fermé au public

@pytest.mark.parametrize("chemin", ["/modules/installer", "/finances/stripe", "/batir/sonde", "/batir/sauvegarde", "/batir/deployer", "/connexion",
                                    "/connexion/abc", "/poche/abc", "/route/qui/n-existe/pas"])
def test_ce_qui_ecrit_hors_du_bac_est_ferme(publique, chemin):
    c = _entrer()
    avant = _organisations()
    r = c.post(chemin, data={"email": "x@y.example", "cle": "sk_test_x", "domaine": "exemple.fr"})
    assert r.status_code == 303 and r.headers["location"] == "/bureau?m=demo_ferme", (chemin, r.status_code, r.headers.get("location"))
    assert "fermée dans la démonstration en ligne" in c.get("/bureau?m=demo_ferme").text and _organisations() == avant


def test_la_liste_des_ecritures_ouvertes_est_fermee_par_defaut(publique):
    for ouvert in ("/demo/entrer", "/deconnexion", "/demande", "/decisions/abc/approuver", "/decisions/abc/refuser", "/finances/charges", "/finances/ventes",
                   "/contacts", "/contacts/oublier", "/contacts/abc/echanges", "/contacts/abc/droits", "/vitrine/ouvrir", "/vitrine/fermer"):
        assert demo.post_permis(ouvert), ouvert
    for ferme in ("/modules/installer", "/finances/stripe", "/batir/sonde", "/batir/sauvegarde", "/batir/deployer", "/connexion", "/poche/x", "/demande/",
                  "/demande/../modules/installer", "/DEMANDE", "/contacts/a/b/echanges", "", "/"):
        assert not demo.post_permis(ferme), ferme
    # chaque route d'écriture du bureau est rangée d'un côté ou de l'autre : une route ajoutée demain arrive fermée
    import re

    src = (RACINE / "core" / "bureau" / "app.py").read_text(encoding="utf-8")
    routes = re.findall(r'^@app\.post\("([^"]+)"', src, re.M)
    assert len(routes) >= 20
    ouvertes = {r for r in routes if demo.post_permis(re.sub(r"\{[^}]+\}", "abc", r))}
    assert ouvertes == {"/demo/entrer", "/deconnexion", "/demande", "/decisions/{decision_id}/{action}", "/finances/charges", "/finances/ventes", "/contacts",
                        "/contacts/{cid}/echanges", "/contacts/{cid}/droits", "/contacts/oublier", "/vitrine/ouvrir", "/vitrine/fermer"}


def test_les_pages_ne_sont_pas_indexees_et_disent_ce_qu_est_le_bac(publique):
    anonyme = TestClient(bureau.app, follow_redirects=False)
    r = anonyme.get("/connexion")
    assert r.headers["x-robots-tag"] == "noindex, nofollow"
    assert "votre propre bac à sable" in r.text and "s'efface au bout d'une heure" in r.text and f'href="{demo.DEPOT}"' in r.text
    c = _entrer()
    page = c.get("/bureau")
    import html

    texte = html.unescape(page.text)
    assert page.headers["x-robots-tag"] == "noindex, nofollow" and "Installer la vôtre" in texte and "Votre bac à sable s'efface au bout d'une heure." in texte
    assert anonyme.get("/healthz").headers["x-robots-tag"] == "noindex, nofollow"


def test_toutes_les_tables_d_une_organisation_sont_effacees():
    with db.connexion() as c:
        tables = [r["name"] for r in c.lignes("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")]
        avec_org = {t for t in tables if any(col["name"] == "org_id" for col in c.lignes(f"PRAGMA table_info({t})"))}
    assert avec_org == set(demo.TABLES_PAR_ORGANISATION), avec_org ^ set(demo.TABLES_PAR_ORGANISATION)      # une table ajoutée demain doit être effacée aussi
    assert set(tables) - avec_org == {"organisations"}
    assert demo.TABLES_PAR_ORGANISATION[-1] == "utilisateurs"
    # les requêtes d'effacement sont écrites en toutes lettres, une par table, dans le même ordre
    assert demo._EFFACEMENTS == tuple("DELETE FROM " + t + " WHERE org_id = ?" for t in demo.TABLES_PAR_ORGANISATION)


# ---------------------------------------------------------------- rien ne change ailleurs

def test_la_demonstration_locale_garde_son_entreprise_unique(locale):
    assert _organisations() == 1                                              # créée au démarrage, comme avant
    a, b = _entrer(), _entrer()
    assert _organisations() == 1 and _org_de(a) == _org_de(b)
    page = a.get("/bureau")
    assert "x-robots-tag" not in page.headers and "Installer la vôtre" not in page.text and "bac à sable" not in page.text
    assert not demo.publique() and demo.post_permis("/modules/installer") and demo.post_permis("/batir/sonde")
    with db.connexion() as c:                                                 # la purge ne touche jamais la démonstration locale
        c.executer("UPDATE utilisateurs SET derniere_connexion = ?", ("2020-01-01T00:00:00+00:00",))
    assert demo.purger_bacs() == 0 and _organisations() == 1


def test_le_reglage_public_ne_sert_qu_a_la_demonstration(monkeypatch):
    monkeypatch.delenv("CORE_DEMO", raising=False)
    monkeypatch.setenv("CORE_DEMO_PUBLIQUE", "1")
    assert not demo.publique() and demo.publique_demandee_a_tort() and demo.post_permis("/modules/installer")
    monkeypatch.setenv("CORE_DEMO", "1")
    assert demo.publique() and not demo.publique_demandee_a_tort()
    monkeypatch.setenv("CORE_DEMO_PUBLIQUE", "oui")                           # seule la valeur exacte « 1 » l'active
    assert not demo.publique() and not demo.publique_demandee_a_tort()
    src = (RACINE / "core" / "bureau" / "app.py").read_text(encoding="utf-8")
    assert src.index("if demo.publique_demandee_a_tort():") < src.index("if demo.actif():\n    demo.demarrer(app)") and "raise RuntimeError(\"CORE_DEMO_PUBLIQUE=1 demande CORE_DEMO=1" in src
    for fichier in ("docker-compose.yml", ".env.example", "docker-compose.demo.yml"):
        assert "CORE_DEMO_PUBLIQUE" not in (RACINE / fichier).read_text(encoding="utf-8"), fichier        # jamais dans une installation ordinaire


def test_le_fichier_d_hebergement_est_durci_et_documente():
    import yaml

    compose = yaml.safe_load((RACINE / "docker-compose.demo-publique.yml").read_text(encoding="utf-8"))
    bureau_, caddy = compose["services"]["core-app"], compose["services"]["caddy"]
    env = bureau_["environment"]
    assert (env["CORE_DEMO"], env["CORE_DEMO_PUBLIQUE"], env["CORE_ENV"], env["ETOILES_GITHUB"]) == ("1", "1", "demo", "0")
    assert env["DATABASE_URL"] == "sqlite:////tmp/demo.sqlite" and env["APP_ORIGIN"] == "https://${CORE_DOMAINE}" and env["FORWARDED_ALLOW_IPS"] == "*"
    assert "ports" not in bureau_ and caddy["ports"] == ["80:80", "443:443"]                  # le bureau n'est joignable que par Caddy
    assert bureau_["read_only"] is True and bureau_["cap_drop"] == ["ALL"] and bureau_["security_opt"] == ["no-new-privileges:true"]
    assert bureau_["pids_limit"] and bureau_["mem_limit"] and caddy["pids_limit"] and caddy["mem_limit"]
    assert "volumes" not in bureau_ and bureau_["image"].startswith("ghcr.io/zelij-ai/zelij-core:")          # rien de durable, image publiée
    assert caddy["depends_on"]["core-app"]["condition"] == "service_healthy"
    for guide in ("docs/INSTALLATION.md", "docs/INSTALLATION.en.md"):
        assert "docker-compose.demo-publique.yml" in (RACINE / guide).read_text(encoding="utf-8"), guide
    journal = (RACINE / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## 0.10.0" in journal and "La démonstration en ligne" in journal
