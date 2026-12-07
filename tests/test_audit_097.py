"""Audit externe du 26/10/2026 (AUDIT-ZC-2026-10-26-FINAL), lot 0.9.7 : CC-07 (règle de sortie à chaque saut) et CC-08
(fichiers sensibles jamais lus, recopie contrôlée sur titre, description, chemins et formes encodées, proposition refusée
après lecture des finances ou des contacts)."""
import base64

from core import executeur, reseau


class _Reponse:
    def __init__(self, statut, location=None, corps=b"<html>ok</html>"):
        self.status_code, self._corps, self.encoding = statut, corps, "utf-8"
        self.headers = {"location": location} if location else {}
        self.is_redirect = location is not None
        self.next_request = type("R", (), {"url": location})() if location else None

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def iter_bytes(self):
        yield self._corps


class _Client:
    """Un client qui redirige la première adresse vers `vers`, puis répond 200."""
    def __init__(self, vers):
        self.vers, self.vus = vers, []

    def stream(self, methode, url, headers=None, extensions=None, follow_redirects=False):
        self.vus.append((headers or {}).get("Host"))        # la connexion part vers l'adresse contrôlée ; le nom demandé est dans Host (0.10)
        return _Reponse(302, self.vers) if len(self.vus) == 1 else _Reponse(200)


def _publique(hote):
    return [".".join(str(n) for n in (93, 184, 216, 34))]   # adresse publique de documentation, assemblée pour le contrôle de publication


def test_cc07_la_regle_de_sortie_vaut_a_chaque_saut():
    client = _Client("https://exfiltration.example/?d=secret")
    permise = lambda u: "entreprise.fr" in u  # noqa: E731 — après lecture privée, seul le site de l'entreprise
    statut, texte, erreur = reseau.lire("https://www.entreprise.fr/page", client=client, resoudre=_publique, sortie_permise=permise)
    assert statut == 0 and erreur.startswith("adresse refusée") and "redirection" in erreur
    assert client.vus == ["www.entreprise.fr"]                       # la seconde adresse n'a jamais été contactée
    # sans règle (rien de privé lu), la même redirection est suivie
    client = _Client("https://autre.example/")
    assert reseau.lire("https://www.entreprise.fr/page", client=client, resoudre=_publique)[0] == 200 and len(client.vus) == 2


def test_cc07_l_executeur_passe_sa_regle_a_la_lecture(monkeypatch):
    vus = {}

    def faux_lire(url, *, en_tetes=None, sortie_permise=None):
        vus["regle"] = sortie_permise
        return 200, "<html>ok</html>", ""

    monkeypatch.setattr(reseau, "lire", faux_lire)
    monkeypatch.setenv("SITE_DOMAINE", "https://entreprise.fr")
    executeur.executer_outil("lire_page", {"url": "https://entreprise.fr/"}, {"prive_lu": True})
    assert callable(vus["regle"]) and vus["regle"]("https://www.entreprise.fr/x") and not vus["regle"]("https://ailleurs.example/")


def test_cc08_un_fichier_sensible_ne_se_lit_jamais(monkeypatch):
    from core import depot

    monkeypatch.setattr(depot, "lire", lambda chemin: (_ for _ in ()).throw(AssertionError("le dépôt ne doit pas être lu")))
    for chemin in (".env", "config/.env.production", "certs/site.pem", "keys/id_ed25519", "secrets/db-password.txt"):
        assert executeur._outil_batisseur("depot_lire", {"chemin": chemin}, {"valeurs_sensibles": set()}).startswith("refus : ce fichier est sensible"), chemin


def test_cc08_titre_description_chemins_et_formes_encodees(monkeypatch):
    from core import depot

    monkeypatch.setattr(depot, "proposer", lambda fichiers, *, titre, description, par: {"ok": True})
    secret = "sk-live-ABCDEFGH12345678"
    ctx = {"valeurs_sensibles": {secret}, "acteur": "le Bâtisseur"}
    assert executeur._outil_batisseur("depot_proposer", {"fichiers": {"index.html": "<p>propre</p>"}, "titre": f"note {secret}"}, ctx) == executeur.REFUS_SECRET
    assert executeur._outil_batisseur("depot_proposer", {"fichiers": {"index.html": "<p>propre</p>"}, "description": secret}, ctx) == executeur.REFUS_SECRET
    assert executeur._outil_batisseur("depot_proposer", {"fichiers": {f"notes/{secret}.txt": "x"}}, ctx) == executeur.REFUS_SECRET
    b64 = base64.b64encode(secret.encode()).decode()
    assert executeur._outil_batisseur("depot_proposer", {"fichiers": {"a.js": f"const k = '{b64}'"}}, ctx) == executeur.REFUS_SECRET
    assert executeur._outil_batisseur("depot_proposer", {"fichiers": {"a.js": f"const k = '{b64.rstrip('=')}'"}}, ctx) == executeur.REFUS_SECRET
    assert executeur._outil_batisseur("depot_proposer", {"fichiers": {"a.txt": secret.encode().hex()}}, ctx) == executeur.REFUS_SECRET
    assert '"ok": true' in executeur._outil_batisseur("depot_proposer", {"fichiers": {"index.html": "<p>propre</p>"}, "titre": "Accueil"}, ctx)


def test_cc08_pas_de_proposition_apres_lecture_des_finances(monkeypatch):
    from core import depot

    monkeypatch.setattr(depot, "proposer", lambda *a, **k: (_ for _ in ()).throw(AssertionError("rien ne doit partir")))
    ctx = {"valeurs_sensibles": set(), "prive_lu_hors_depot": True}
    assert executeur._outil_batisseur("depot_proposer", {"fichiers": {"index.html": "<p>ok</p>"}}, ctx) == executeur.REFUS_PROPOSER_PRIVE
    assert "point_finances" in executeur.OUTILS_PRIVES_HORS_DEPOT and "depot_lire" not in executeur.OUTILS_PRIVES_HORS_DEPOT


# ---------------------------------------------------------------- CC-10, CC-02, CC-14 (PR B)

import pytest  # noqa: E402

from core import db, gouvernance, poche  # noqa: E402
from core.bureau import connexion as cx  # noqa: E402
from core.cibles import ssh  # noqa: E402
from core.schema import migrer  # noqa: E402


def _org_avec_fondateur(c):
    oid = db.nouvel_id()
    c.executer("INSERT INTO organisations (id, nom, cree_le) VALUES (?,?,?)", (oid, "Audit SAS", db.maintenant()))
    email = f"fondateur-{oid[:6]}@test-audit.fr"
    c.executer("INSERT INTO utilisateurs (id, org_id, email, role, cree_le) VALUES (?,?,?,?,?)", (db.nouvel_id(), oid, email, "fondateur", db.maintenant()))
    return oid, email


def _paquet(**k):
    base = dict(demandeur="Camille Aubert (chef-de-cabinet), cheffe de cabinet", objectif="Supprimer l'ancien site", proposition="Retirer le site v1",
                options=["Maintenant", "Dans un mois", "Jamais"], recommandation="Maintenant", reversibilite="irreversible",
                retour_arriere=["restaurer la sauvegarde"], agent_cible="batisseur", tache="retirer le dossier v1")
    base.update(k)
    return gouvernance.Paquet(**base)


def test_cc10_seuil_de_lecture_robuste(monkeypatch):
    for brut, attendu in (("", 200.0), ("abc", 200.0), ("-5", 200.0), ("inf", 200.0), ("nan", 200.0), ("0", 200.0), ("50", 50.0)):
        monkeypatch.setenv("DECIDER_SEUIL_EUR", brut)
        assert gouvernance.seuil_lecture_eur() == attendu, brut
    monkeypatch.setenv("DECIDER_SEUIL_EUR", "100")
    assert gouvernance.exige_lecture({"reversibilite": "reversible", "impact_eur": 100}) is False
    assert gouvernance.exige_lecture({"reversibilite": "reversible", "impact_eur": 100.01}) is True
    assert gouvernance.exige_lecture({"reversibilite": "partielle", "impact_eur": 0}) is True
    assert gouvernance.exige_lecture({"reversibilite": "reversible", "impact_eur": "n'importe quoi"}) is False


def test_cc10_la_case_j_ai_lu_est_verifiee_par_le_serveur(monkeypatch):
    migrer()
    monkeypatch.delenv("DECIDER_SEUIL_EUR", raising=False)
    with db.connexion() as c:
        oid, email = _org_avec_fondateur(c)
        did = gouvernance.ouvrir(c, oid, _paquet())
        assert gouvernance.lire(c, oid, did)["lecture_exigee"] is True
        with pytest.raises(ValueError, match="^lecture"):
            gouvernance.decider(c, oid, did, "approuver", par=email)
        assert gouvernance.lire(c, oid, did)["etat"] == "en_attente"          # rien n'a bougé
        assert gouvernance.decider(c, oid, did, "approuver", par=email, lu=True)["etat"] == "approuvee"
        # au-dessus du seuil, même règle ; réversible et sous le seuil, pas de case
        d2 = gouvernance.ouvrir(c, oid, _paquet(reversibilite="reversible", retour_arriere=[], impact_eur=250))
        with pytest.raises(ValueError, match="^lecture"):
            gouvernance.decider(c, oid, d2, "approuver", par=email)
        d3 = gouvernance.ouvrir(c, oid, _paquet(reversibilite="reversible", retour_arriere=[], impact_eur=20))
        assert gouvernance.decider(c, oid, d3, "approuver", par=email)["etat"] == "approuvee"
        # refuser ne demande jamais la case
        d4 = gouvernance.ouvrir(c, oid, _paquet())
        assert gouvernance.decider(c, oid, d4, "refuser", par=email)["etat"] == "refusee"


def test_cc10_liens_et_telegram_ne_peuvent_que_refuser(monkeypatch):
    migrer()
    monkeypatch.delenv("DECIDER_SEUIL_EUR", raising=False)
    with db.connexion() as c:
        oid, email = _org_avec_fondateur(c)
        did = gouvernance.ouvrir(c, oid, _paquet())
        d = gouvernance.lire(c, oid, did)
        with pytest.raises(ValueError, match="^bureau$"):
            poche._trancher(c, oid, did, "approuver", email=email, canal="lien e-mail")
        assert gouvernance.lire(c, oid, did)["etat"] == "en_attente"
        assert [b["text"] for b in poche.clavier(d)["inline_keyboard"][0]] == ["✖ Refuser"]
        texte = poche.texte_decision(d, {"approuver": "https://bureau.test/poche/a", "refuser": "https://bureau.test/poche/r"})
        assert "Si vous approuvez : batisseur exécute « retirer le dossier v1 »" in texte
        assert "depuis le bureau seulement" in texte and "https://bureau.test/poche/a" not in texte and "https://bureau.test/poche/r" in texte
        # une décision ordinaire garde ses deux boutons et son lien d'approbation
        d_ord = gouvernance.lire(c, oid, gouvernance.ouvrir(c, oid, _paquet(reversibilite="reversible", retour_arriere=[], impact_eur=5)))
        assert [b["text"] for b in poche.clavier(d_ord)["inline_keyboard"][0]] == ["✅ Approuver", "✖ Refuser"]
        assert "https://bureau.test/poche/a" in poche.texte_decision(d_ord, {"approuver": "https://bureau.test/poche/a", "refuser": "https://bureau.test/poche/r"})
        assert poche._trancher(c, oid, did, "refuser", email=email, canal="Telegram")["etat"] == "refusee"


def test_cc02_fondateur_email_obligatoire_en_production(monkeypatch):
    monkeypatch.setenv("CORE_ENV", "production")
    monkeypatch.delenv("FONDATEUR_EMAIL", raising=False)
    with pytest.raises(RuntimeError, match="FONDATEUR_EMAIL"):
        cx.verifier_production()
    monkeypatch.setenv("FONDATEUR_EMAIL", "fondateur@exemple.fr")
    cx.verifier_production()
    monkeypatch.delenv("CORE_ENV", raising=False)
    monkeypatch.delenv("FONDATEUR_EMAIL", raising=False)
    cx.verifier_production()                                 # hors production : rien d'exigé
    assert "cx.verifier_production()" in open("core/bureau/app.py", encoding="utf-8").read()


def test_cc14_cle_d_hote_obligatoire_des_qu_une_cible_ssh_existe(monkeypatch):
    for k, v in (("SSH_HOTE", "srv.exemple.fr"), ("SSH_UTILISATEUR", "deploy"), ("SSH_CLE", "/run/secrets/cle"), ("SITE_DOSSIER", "/var/www/site")):
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("SSH_CLE_HOTE", raising=False)
    appels = []
    executer = lambda args, entree=None: appels.append(args) or (0, "ok")  # noqa: E731
    assert ssh.installer(executer_cmd=executer)["detail"] == ssh.REFUS_CLE_HOTE
    assert ssh.deployer("v1", b"", executer_cmd=executer)["detail"] == ssh.REFUS_CLE_HOTE
    assert ssh.versions(executer_cmd=executer)["detail"] == ssh.REFUS_CLE_HOTE
    assert appels == []                                      # aucune commande n'est partie
    with pytest.raises(RuntimeError):
        ssh.options_hote({"hote": "srv.exemple.fr", "port": 22})
    monkeypatch.setenv("SSH_CLE_HOTE", "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIFAKEKEYFORTESTSONLY")
    assert ssh.installer(executer_cmd=executer)["ok"] is True and len(appels) == 1


# ---------------------------------------------------------------- C-10, C-11, C-16, C-21, C-22 (PR C)

from pathlib import Path  # noqa: E402

import yaml  # noqa: E402

from core import etoiles, passerelle  # noqa: E402

RACINE = Path(__file__).resolve().parent.parent


class _Compose(yaml.SafeLoader):
    """Le YAML de Compose avec ses étiquettes propres (`!reset`), lues comme leur valeur."""


_Compose.add_constructor("!reset", lambda loader, node: loader.construct_sequence(node) if isinstance(node, yaml.SequenceNode) else None)


def _compose(nom: str) -> dict:
    return yaml.load((RACINE / nom).read_text(encoding="utf-8"), Loader=_Compose)


def test_c10_taux_plafond_tarifs_et_delai_jamais_absurdes(monkeypatch):
    for brut in ("", "abc", "-1", "0", "inf", "nan"):
        monkeypatch.setenv("TAUX_USD_EUR", brut)
        monkeypatch.setenv("PLAFOND_MENSUEL_EUR", brut)
        monkeypatch.setenv("MODELE_DELAI_S", brut)
        assert passerelle.taux_usd_eur() == 0.92 and passerelle.delai_modele_s() == 180.0, brut
        assert passerelle.plafond_mensuel_eur() == (0.0 if brut == "0" else 50.0), brut      # 0 = tout bloquer, réglage voulu
    monkeypatch.setenv("TAUX_USD_EUR", "1.1")
    monkeypatch.setenv("PLAFOND_MENSUEL_EUR", "12.5")
    monkeypatch.setenv("MODELE_DELAI_S", "30")
    assert (passerelle.taux_usd_eur(), passerelle.plafond_mensuel_eur(), passerelle.delai_modele_s()) == (1.1, 12.5, 30.0)
    monkeypatch.setenv("MODELE_TARIFS", '{"infini": [1, "inf", 0], "nan": ["nan", 1, 0], "ok": [1, 2, 0.5]}')
    assert passerelle.tarifs_declares() == {"ok": (1.0, 2.0, 0.5)}


def test_c10_tarif_inconnu_au_plus_cher_de_la_table_et_tokens_jamais_negatifs(monkeypatch):
    monkeypatch.delenv("MODELE_TARIFS", raising=False)
    usage = {"input_tokens": 1_000_000, "output_tokens": 1_000_000}
    plus_cher = max(passerelle.TARIFS_USD_PAR_MILLION.values(), key=lambda t: t[0] + t[1])
    assert passerelle.TARIF_MAX == plus_cher and passerelle.cout_usd("modele-inconnu", usage) == round(plus_cher[0] + plus_cher[1], 6)
    assert passerelle.cout_usd("claude-sonnet-5-5", {"input_tokens": -5_000_000, "output_tokens": -1}) == 0.0
    r = passerelle.depuis_openai({"choices": [{"message": {"content": "x"}}], "usage": {"prompt_tokens": 10, "completion_tokens": -3, "prompt_tokens_details": {"cached_tokens": 50}}})
    assert (r.usage.input_tokens, r.usage.output_tokens, r.usage.cache_read_input_tokens) == (0, 0, 50)


def test_c11_hote_lu_comme_une_adresse_et_cle_masquee_avant_la_coupe(monkeypatch):
    monkeypatch.setenv("MODELE_FOURNISSEUR", "openai")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://user:motdepasse@modele.exemple.fr:8443/v1/")
    d = passerelle.description()
    assert d["libelle"] == "modele.exemple.fr" and d["local"] is False and "motdepasse" not in d["libelle"]
    monkeypatch.setenv("OPENAI_BASE_URL", "http://[::1]:11434/v1")
    assert passerelle.description()["local"] is True
    cle = "cle-" + "k" * 40
    texte = "x" * 150 + " Incorrect API key provided: " + cle + " (fin)"        # la clé à cheval sur la coupe à 200 caractères
    masque = passerelle.detail_erreur(texte, cle)
    assert cle not in masque and "***" in masque and len(masque) <= 200
    assert cle[:12] not in masque                                               # pas même un début de clé


def test_c16_l_encart_etoile_est_coupe_par_defaut(monkeypatch):
    monkeypatch.delenv("ETOILES_GITHUB", raising=False)
    assert etoiles.actif() is False
    monkeypatch.setenv("ETOILES_GITHUB", "1")
    assert etoiles.actif() is True
    monkeypatch.setenv("ETOILES_GITHUB", "0")
    assert etoiles.actif() is False
    doc = (RACINE / "docs" / "INSTALLATION.md").read_text(encoding="utf-8")
    assert "Ce qui sort sur le réseau" in doc and "ne téléphone à personne" not in doc
    for destination in ("api.telegram.org", "api.osv.dev", "api.github.com", "ETOILES_GITHUB"):
        assert destination in doc, destination


def test_c21_c22_compose_limites_et_demarrage_ordonne():
    compose = _compose("docker-compose.yml")
    for nom in ("core-app", "core-db"):
        s = compose["services"][nom]
        assert s.get("pids_limit") and s.get("mem_limit"), nom
    caddy = _compose("docker-compose.tls.yml")["services"]["caddy"]
    assert caddy["depends_on"]["core-app"]["condition"] == "service_healthy" and caddy.get("pids_limit") and caddy.get("mem_limit")
    dockerfile = (RACINE / "Dockerfile").read_text(encoding="utf-8")
    assert "HEALTHCHECK" in dockerfile and "/healthz" in dockerfile      # la condition s'appuie sur ce contrôle
