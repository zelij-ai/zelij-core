"""Publier une page de bout en bout sans sortir du bureau (0.10.1) : l'entrée de la page d'index part dans la même demande de
fusion ; le bureau fusionne la demande qu'il a ouverte, et elle seule, si son contenu n'a pas bougé ; une mise en ligne demandée
en langage libre ouvre la décision que l'outil de déploiement reconnaît."""
import base64
import json
import re
from datetime import date
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from core import db, executeur, publication
from core.bureau import app as bureau
from core.bureau import connexion as cx
from core.cibles import ssh
from core.executeur import Executeur
from core.schema import migrer

ENVOIS: list = []
PAGE = {"title": "Sortie de l'édition <Deluxe>", "meta_description": "Ce que contient l'édition, avec les sources.", "h1": "Sortie de l'édition Deluxe",
        "intro": "Le point du jour.", "sections": [{"h2": "Le contenu", "texte": "Trois éléments."}], "sources": [{"title": "Annonce", "url": "https://exemple.fr/annonce"}]}
INDEX = "<h1>Actus</h1>\n<ul class=\"actus\">\n<!-- zelij:entrees -->\n<li><a href=\"/ancienne/\">Ancienne</a></li>\n</ul>\n"
IP = ".".join(["93", "184", "216", "34"])   # adresse publique quelconque, assemblée pour le contrôle de publication
VARIABLES = ("SITE_DEPOT", "GITHUB_TOKEN", "SITE_PREFIXE", "SITE_DOMAINE", "SITE_INDEX", "SITE_GABARIT_ENTREE", "PUBLICATION_FUSION", "WP_URL", "WP_USER", "WP_APP_PASSWORD",
             "SSH_HOTE", "SSH_CLE_HOTE", "SSH_UTILISATEUR", "SSH_CLE", "SITE_DOSSIER")


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    ENVOIS.clear()
    monkeypatch.setattr(cx, "envoyer_mail", lambda to, sujet, corps: ENVOIS.append((to, sujet, corps)) or True)
    for k in VARIABLES:
        monkeypatch.delenv(k, raising=False)
    yield
    bureau.app.state.executeur = Executeur()


def _b64(texte: str) -> str:
    return base64.b64encode(texte.encode("utf-8")).decode()


def _org(c):
    oid = db.nouvel_id()
    c.executer("INSERT INTO organisations (id, nom, cree_le) VALUES (?,?,?)", (oid, "Bout en bout SAS", db.maintenant()))
    return oid


def _reponse(texte):
    return SimpleNamespace(content=[SimpleNamespace(type="text", text=texte)], stop_reason="end_turn",
                           usage=SimpleNamespace(input_tokens=300, output_tokens=80, cache_read_input_tokens=0))


def _outil(nom):
    return SimpleNamespace(content=[SimpleNamespace(type="tool_use", id="t1", name=nom, input={})], stop_reason="tool_use",
                           usage=SimpleNamespace(input_tokens=10, output_tokens=10, cache_read_input_tokens=0))


def _connecter(email):
    client = TestClient(bureau.app, follow_redirects=False)
    client.post("/connexion", data={"email": email})
    lien = re.search(r"http://testserver/connexion/(\S+)", ENVOIS[-1][2]).group(1)
    client.post(f"/connexion/{lien}")
    client.headers["origin"] = "http://testserver"
    client.headers["x-csrf-token"] = cx.jeton_csrf(cx.lire_session(client.cookies[cx.COOKIE]))
    return client


# ---------------------------------------------------------------- lot 1 : l'entrée de la page d'index

def test_inserer_entree_apres_le_repere():
    jour = date(2026, 12, 26)
    sortie = publication.inserer_entree(INDEX, None, PAGE, url="https://exemple.fr/sortie/", jour=jour)
    lignes = sortie.split("\n")
    assert lignes[2] == publication.REPERE                                    # le repère reste en place pour la page suivante
    assert lignes[3] == '<li><a href="https://exemple.fr/sortie/">Sortie de l&#x27;édition &lt;Deluxe&gt;</a> <small>26/12/2026</small></li>'
    assert lignes[4].startswith('<li><a href="/ancienne/">')                  # la nouvelle entrée passe en tête, les anciennes suivent
    gabarit = '<li class="actu"><time datetime="{{date_iso}}">{{date}}</time> <a href="{{url}}">{{titre}}</a><p>{{description}}</p></li>\n'
    avec = publication.inserer_entree(INDEX, gabarit, PAGE, url="/sortie/", jour=jour)
    assert '<li class="actu"><time datetime="2026-12-26">26/12/2026</time> <a href="/sortie/">' in avec and "<p>Ce que contient l&#x27;édition, avec les sources.</p>" in avec
    assert publication.inserer_entree(avec, gabarit, PAGE, url="/sortie/", jour=jour) is None          # déjà listée : rien n'est ajouté deux fois
    assert publication.inserer_entree("<ul></ul>", None, PAGE, url="/sortie/") is None                 # pas de repère : la page d'index n'est pas devinée
    assert "{{url}}" not in publication.inserer_entree(INDEX, "<li>gabarit sans adresse</li>", PAGE, url="/sortie/")   # gabarit inutilisable : entrée sobre


def _github(appels, *, index=INDEX, pr=None, fichiers=None, fusion=200):
    """Un GitHub de test : dépôt fondateur/site, branche main, page d'index facultative, une demande de fusion n° 7."""
    def handler(req: httpx.Request) -> httpx.Response:
        corps = json.loads(req.content) if req.content else None
        appels.append((req.method, req.url.path, corps))
        p = req.url.path
        if p == "/repos/fondateur/site":
            return httpx.Response(200, json={"default_branch": "main"})
        if p.endswith("/git/ref/heads/main"):
            return httpx.Response(200, json={"object": {"sha": "base000"}})
        if p.endswith("/git/refs"):
            return httpx.Response(201, json={})
        if p.endswith("/contents/index.html") and req.method == "GET":
            return httpx.Response(200, json={"content": _b64(index), "sha": "blob-index"}) if index is not None else httpx.Response(404, json={})
        if "/contents/_gabarit/" in p:
            return httpx.Response(404, json={})
        if p.endswith("/contents/index.html") and req.method == "PUT":
            return httpx.Response(200, json={"commit": {"sha": "tete-index"}})
        if "/contents/" in p and req.method == "PUT":
            return httpx.Response(201, json={"commit": {"sha": "tete-page"}})
        if p.endswith("/pulls") and req.method == "POST":
            return httpx.Response(201, json={"number": 7, "html_url": "https://github.com/fondateur/site/pull/7"})
        if p.endswith("/pulls/7") and req.method == "GET":
            return httpx.Response(200, json=pr)
        if p.endswith("/pulls/7/files"):
            return httpx.Response(200, json=fichiers)
        if p.endswith("/pulls/7/merge"):
            return httpx.Response(fusion, json={"merged": fusion == 200})
        return httpx.Response(500, json={})
    return httpx.Client(transport=httpx.MockTransport(handler))


def _site(monkeypatch, *, index=True):
    monkeypatch.setenv("SITE_DEPOT", "fondateur/site")
    monkeypatch.setenv("GITHUB_TOKEN", "github_pat_x")
    if index:
        monkeypatch.setenv("SITE_INDEX", "/index.html")


def test_la_demande_de_fusion_porte_aussi_l_entree_d_index(monkeypatch):
    migrer()
    _site(monkeypatch)
    appels: list = []
    with db.connexion() as c:
        oid = _org(c)
        pid = publication.enregistrer_brouillon(c, oid, PAGE, par="croissance")
        res = publication.publier(c, oid, pid, par="fondateur", client=_github(appels))
        pub = publication.lire(c, oid, pid)
    assert res["ok"] and "entrée ajoutée dans index.html" in res["detail"]
    puts = [a for a in appels if a[0] == "PUT"]
    assert [a[1].rsplit("/contents/", 1)[1] for a in puts] == ["sortie-de-l-edition-deluxe/index.html", "index.html"]
    page, index = puts
    assert index[2]["branch"] == page[2]["branch"] and index[2]["sha"] == "blob-index"       # même branche, donc même demande de fusion
    ecrit = base64.b64decode(index[2]["content"]).decode("utf-8")
    assert '<!-- zelij:entrees -->\n<li><a href="/sortie-de-l-edition-deluxe/">' in ecrit and "/ancienne/" in ecrit
    assert pub["etat"] == "proposee" and pub["tete"] == "tete-index"                         # la tête relevée est celle du dernier fichier écrit
    assert not any(a[1].endswith("/merge") for a in appels)                                  # proposer n'est pas fusionner


@pytest.mark.parametrize("index, attendu", [(None, "introuvable"), ("<ul></ul>", "inchangé")])
def test_sans_page_d_index_ou_sans_repere_la_page_part_quand_meme(monkeypatch, index, attendu):
    migrer()
    _site(monkeypatch)
    appels: list = []
    with db.connexion() as c:
        oid = _org(c)
        pid = publication.enregistrer_brouillon(c, oid, PAGE, par="croissance")
        res = publication.publier(c, oid, pid, par="fondateur", client=_github(appels, index=index))
        pub = publication.lire(c, oid, pid)
    assert res["ok"] and attendu in res["detail"] and pub["tete"] == "tete-page"
    assert len([a for a in appels if a[0] == "PUT"]) == 1                                   # seule la page est écrite, l'index n'est pas touché


def test_sans_site_index_rien_ne_change(monkeypatch):
    migrer()
    _site(monkeypatch, index=False)
    appels: list = []
    with db.connexion() as c:
        oid = _org(c)
        pid = publication.enregistrer_brouillon(c, oid, PAGE, par="croissance")
        res = publication.publier(c, oid, pid, par="fondateur", client=_github(appels))
    assert res["ok"] and res["detail"] == "demande de fusion n° 7 sur fondateur/site"
    assert not any("index.html" == a[1].rsplit("/contents/", 1)[-1] for a in appels)


# ---------------------------------------------------------------- lot 2 : la fusion depuis le bureau

def _proposee(c, monkeypatch, appels):
    oid = _org(c)
    pid = publication.enregistrer_brouillon(c, oid, PAGE, par="croissance")
    assert publication.publier(c, oid, pid, par="fondateur", client=_github(appels))["ok"]
    appels.clear()
    return oid, pid


def _pr(pid, **ecarts):
    pr = {"state": "open", "head": {"ref": f"agents/sortie-de-l-edition-deluxe-{pid[:6]}", "sha": "tete-index", "repo": {"full_name": "Fondateur/Site"}},
          "base": {"ref": "main", "repo": {"default_branch": "main"}}}
    for chemin, valeur in ecarts.items():
        cible = pr
        *parents, cle = chemin.split("__")
        for parent in parents:
            cible = cible[parent]
        cible[cle] = valeur
    return pr


FICHIERS = [{"filename": "sortie-de-l-edition-deluxe/index.html", "status": "added"}, {"filename": "index.html", "status": "modified"}]


def test_le_bureau_fusionne_la_demande_qu_il_a_ouverte(monkeypatch):
    migrer()
    _site(monkeypatch)
    appels: list = []
    with db.connexion() as c:
        oid, pid = _proposee(c, monkeypatch, appels)
        res = publication.fusionner(c, oid, pid, par="fondateur", client=_github(appels, pr=_pr(pid), fichiers=FICHIERS))
        pub = publication.lire(c, oid, pid)
        journal = [r["action"] for r in c.lignes("SELECT action FROM journal WHERE org_id = ?", (oid,))]
        assert res["ok"] and "fusionnée" in res["detail"] and pub["etat"] == "fusionnee" and pub["etat_libelle"] == "Fusionnée"
        fusion = next(a for a in appels if a[1].endswith("/pulls/7/merge"))
        assert fusion[0] == "PUT" and fusion[2]["sha"] == "tete-index"         # GitHub refuse lui-même si la tête bouge entre la lecture et le geste
        assert "publication.fusionnee" in journal
        # une page déjà fusionnée ne l'est pas deux fois
        appels.clear()
        assert not publication.fusionner(c, oid, pid, par="fondateur", client=_github(appels))["ok"] and appels == []


@pytest.mark.parametrize("ecarts, fichiers, motif", [
    ({"head__sha": "autre-tete"}, FICHIERS, "a changé depuis la proposition"),                       # un commit ajouté après la proposition
    ({"head__ref": "agents/autre-page-abc123"}, FICHIERS, "pas celle que le bureau a ouverte"),      # une autre branche
    ({"head__repo": {"full_name": "inconnu/site"}}, FICHIERS, "pas celle que le bureau a ouverte"),  # une branche d'un autre dépôt
    ({"base__ref": "production"}, FICHIERS, "pas celle que le bureau a ouverte"),                    # pas vers la branche principale
    ({"state": "closed"}, FICHIERS, "n'est plus ouverte"),
    ({}, FICHIERS + [{"filename": ".github/workflows/deploy.yml", "status": "added"}], "autre chose que la page"),
    ({}, [{"filename": "index.html", "status": "removed"}], "autre chose que la page"),
    ({}, [], "autre chose que la page"),
])
def test_la_fusion_est_refusee_des_qu_un_controle_echoue(monkeypatch, ecarts, fichiers, motif):
    migrer()
    _site(monkeypatch)
    appels: list = []
    with db.connexion() as c:
        oid, pid = _proposee(c, monkeypatch, appels)
        res = publication.fusionner(c, oid, pid, par="fondateur", client=_github(appels, pr=_pr(pid, **ecarts), fichiers=fichiers))
        pub = publication.lire(c, oid, pid)
        journal = [r["action"] for r in c.lignes("SELECT action FROM journal WHERE org_id = ?", (oid,))]
    assert not res["ok"] and motif in res["detail"]
    assert not any(a[1].endswith("/merge") for a in appels)                    # aucun appel de fusion n'est parti
    assert pub["etat"] == "proposee" and "publication.fusion_refusee" in journal


def test_fusion_refusee_par_github_ou_sans_tete_relevee(monkeypatch):
    migrer()
    _site(monkeypatch)
    appels: list = []
    with db.connexion() as c:
        oid, pid = _proposee(c, monkeypatch, appels)
        res = publication.fusionner(c, oid, pid, par="fondateur", client=_github(appels, pr=_pr(pid), fichiers=FICHIERS, fusion=405))
        assert not res["ok"] and "refusée par GitHub (405)" in res["detail"] and publication.lire(c, oid, pid)["etat"] == "proposee"
        # une demande ouverte avant cette version n'a pas de tête relevée : le bureau ne la fusionne pas à l'aveugle
        c.executer("UPDATE publications SET tete = '' WHERE id = ?", (pid,))
        appels.clear()
        res = publication.fusionner(c, oid, pid, par="fondateur", client=_github(appels))
        assert not res["ok"] and "avant cette version" in res["detail"] and appels == []
        # un brouillon, une page WordPress ou une page inconnue ne se fusionnent pas
        brouillon = publication.enregistrer_brouillon(c, oid, PAGE, par="croissance")
        assert not publication.fusionner(c, oid, brouillon, par="fondateur", client=_github(appels))["ok"] and appels == []
        assert publication.fusionner(c, oid, "inconnue", par="fondateur")["detail"] == "publication introuvable"


def test_bouton_fusionner_reserve_au_fondateur(monkeypatch):
    _site(monkeypatch)
    gestes: list = []
    monkeypatch.setattr(publication, "fusionner", lambda c, org_id, pid, *, par, client=None: gestes.append((pid, par)) or {"ok": pid == "bonne", "detail": "x"})
    c = _connecter("f@fusion-core.fr")
    with db.connexion() as conn:
        org = conn.une("SELECT org_id FROM utilisateurs WHERE email = ?", ("f@fusion-core.fr",))["org_id"]
        pid = publication.enregistrer_brouillon(conn, org, PAGE, par="croissance")
        assert "/fusionner" not in c.get("/publications").text                 # un brouillon n'a pas de bouton
        conn.executer("UPDATE publications SET etat = 'proposee', canal = 'pr', tete = 'abc', reference = 'https://github.com/fondateur/site/pull/7' WHERE id = ?", (pid,))
        conn.commit()
        assert f'action="/publications/{pid}/fusionner"' in c.get("/publications").text
        brut = cx.creer_jeton(conn, "membre@fusion-core.fr", org_id=org)
    assert c.post("/publications/bonne/fusionner").headers["location"].endswith("m=fusion")
    assert c.post("/publications/autre/fusionner").headers["location"].endswith("m=fusion_refusee")
    assert gestes == [("bonne", "f@fusion-core.fr"), ("autre", "f@fusion-core.fr")]
    membre = TestClient(bureau.app, follow_redirects=False)
    assert membre.post(f"/connexion/{brut}").status_code == 303
    membre.headers["origin"] = "http://testserver"
    membre.headers["x-csrf-token"] = cx.jeton_csrf(cx.lire_session(membre.cookies[cx.COOKIE]))
    assert membre.post("/publications/bonne/fusionner").headers["location"].endswith("m=reserve") and len(gestes) == 2    # un membre ne fusionne pas
    assert "/fusionner" not in membre.get("/publications").text


@pytest.mark.parametrize("reglage, attendu", [("1", True), ("", False)])
def test_approuver_vaut_fusion_seulement_si_le_reglage_le_dit(monkeypatch, reglage, attendu):
    _site(monkeypatch)
    if reglage:
        monkeypatch.setenv("PUBLICATION_FUSION", reglage)
    bureau.app.state.executeur = Executeur(lambda **k: _reponse(json.dumps({"decision_requise": False, "reponse": "Voici la page.", "page": PAGE}, ensure_ascii=False)))
    gestes: list = []
    monkeypatch.setattr(publication, "publier", lambda c, org_id, pid, *, par, client=None: gestes.append("publier") or {"ok": True, "url": "https://x/pull/1", "detail": "demande n° 1"})
    monkeypatch.setattr(publication, "fusionner", lambda c, org_id, pid, *, par, client=None: gestes.append("fusionner") or {"ok": True, "detail": "fusionnée"})
    c = _connecter(f"f{int(attendu)}@auto-core.fr")
    c.post("/demande", data={"texte": "Rédige la page", "agent": "croissance"})
    page = c.get("/bureau").text
    assert ("fusionnée par le bureau" in page) is attendu                      # le paquet annonce la fusion avant que le fondateur approuve
    assert ("votre approbation fusionne la page" in page) is attendu
    did = re.search(r'/decisions/([0-9a-f]{32})/approuver', page).group(1)
    c.post(f"/decisions/{did}/approuver")
    assert gestes == (["publier", "fusionner"] if attendu else ["publier"])


# ---------------------------------------------------------------- lot 1 : la mise en ligne demandée en langage libre

def _cible(monkeypatch):
    for k, v in (("SITE_DEPOT", "f/site"), ("GITHUB_TOKEN", "github_pat_x"), ("SSH_HOTE", IP), ("SSH_UTILISATEUR", "u"), ("SSH_CLE", "/k"),
                 ("SITE_DOSSIER", "/srv/site"), ("SSH_CLE_HOTE", "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIFAKEKEYFORTESTSONLY")):
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(ssh, "versions", lambda **k: {"ok": True, "versions": ["v1"], "courante": "v1"})


def test_mise_en_ligne_en_langage_libre_ouvre_la_decision_reconnue(monkeypatch):
    vus: list = []
    monkeypatch.setattr(executeur, "_outil_batisseur", lambda nom, entree, ctx: vus.append((nom, bool(ctx.get("apres_approbation")))) or "vu")
    libre = json.dumps({"decision_requise": False, "mise_en_ligne": True, "reponse": "Je propose la mise en ligne."}, ensure_ascii=False)
    etape = {"n": 0}

    def batisseur(**k):
        etape["n"] += 1
        return _outil("deployer_site") if etape["n"] % 2 else _reponse('{"fait": [], "reste_a_faire": [], "faits_sources": [], "reponse": "fin"}')

    c = _connecter("f@libre-core.fr")
    bureau.app.state.executeur = Executeur(lambda **k: _reponse(libre))
    # sans cible configurée : rien ne s'ouvre, le fondateur n'approuve rien pour rien
    assert c.post("/demande", data={"texte": "Mets le site en ligne", "agent": "batisseur"}).headers["location"].endswith("m=cible_absente")
    assert "/approuver" not in c.get("/bureau").text
    _cible(monkeypatch)
    assert c.post("/demande", data={"texte": "Mets le site en ligne", "agent": "batisseur"}).headers["location"].endswith("m=mise_en_ligne")
    page = c.get("/bureau").text
    assert "Mettre en ligne la branche principale du site" in page and "Demande du fondateur depuis le bureau." in page
    did = re.search(r'/decisions/([0-9a-f-]+)/approuver', page).group(1)
    with db.connexion() as conn:
        d = conn.une("SELECT portee, agent_cible, org_id FROM decisions WHERE id = ?", (did,))
        assert d["portee"] == "mise-en-ligne" and d["agent_cible"] == "batisseur"
        brut = cx.creer_jeton(conn, "membre@libre-core.fr", org_id=d["org_id"])
    bureau.app.state.executeur = Executeur(batisseur)
    c.post(f"/decisions/{did}/approuver")
    assert vus == [("deployer_site", True)]                                    # la décision approuvée ouvre bien l'outil de déploiement
    # un membre peut demander, mais sa demande n'ouvre pas de mise en ligne
    membre = TestClient(bureau.app, follow_redirects=False)
    assert membre.post(f"/connexion/{brut}").status_code == 303
    membre.headers["origin"] = "http://testserver"
    membre.headers["x-csrf-token"] = cx.jeton_csrf(cx.lire_session(membre.cookies[cx.COOKIE]))
    bureau.app.state.executeur = Executeur(lambda **k: _reponse(libre))
    assert membre.post("/demande", data={"texte": "Mets le site en ligne"}).headers["location"].endswith("m=reserve")
    with db.connexion() as conn:
        assert conn.une("SELECT COUNT(*) AS n FROM decisions WHERE org_id = ? AND portee = 'mise-en-ligne'", (d["org_id"],))["n"] == 1
