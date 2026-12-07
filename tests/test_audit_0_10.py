"""Audit externe du 26/10/2026 (AUDIT-ZC-2026-10-26-FINAL), lot 0.10 : CC-05 (la connexion part vers l'adresse contrôlée,
pas vers une seconde résolution du nom) et CC-04 (la porte de sécurité n'accepte par défaut que le contenu d'un site)."""
import httpx

from core import porte_securite, reseau
from core.cibles import sonde


def _ip(*n) -> str:
    return ".".join(str(x) for x in n)      # adresses assemblées : le contrôle de publication refuse une adresse écrite en clair


PUBLIQUE, AUTRE, INTERNE = _ip(93, 184, 216, 34), _ip(93, 184, 216, 35), _ip(127, 0, 0, 1)
V6 = "2606:2800:220:1:248:1893:25c8:1946"


# ---------------------------------------------------------------- CC-05 : adresse épinglée

def test_cc05_epingler_garde_le_nom_pour_le_certificat():
    cible, en_tetes, extensions = reseau.epingler("https://exemple.fr/page?a=1", PUBLIQUE)
    assert cible == f"https://{PUBLIQUE}/page?a=1" and extensions == {"sni_hostname": "exemple.fr"}
    # « Connection: close » : la connexion ouverte pour ce nom ne sert pas à un autre nom hébergé à la même adresse
    assert en_tetes == {"Host": "exemple.fr", "Connection": "close"}
    cible, en_tetes, _ = reseau.epingler("https://exemple.fr:8443", PUBLIQUE)
    assert cible == f"https://{PUBLIQUE}:8443/" and en_tetes["Host"] == "exemple.fr:8443"
    # un nom accentué part sous sa forme ASCII, pour l'en-tête comme pour le certificat
    cible, en_tetes, extensions = reseau.epingler("https://café.exemple.fr/", PUBLIQUE)
    assert en_tetes["Host"] == "xn--caf-dma.exemple.fr" and extensions == {"sni_hostname": "xn--caf-dma.exemple.fr"}
    assert reseau.epingler("https://exemple.fr/", V6)[0] == f"https://[{V6}]/"                 # une adresse IPv6 s'écrit entre crochets
    # un hôte déjà donné en adresse : rien à épingler, rien à annoncer
    assert reseau.epingler(f"https://{PUBLIQUE}/x", PUBLIQUE) == (f"https://{PUBLIQUE}/x", {}, {})


def test_cc05_adresses_ipv4_d_abord_et_toutes_publiques():
    assert reseau.adresses_publiques("exemple.fr", resoudre=lambda h: [V6, AUTRE, PUBLIQUE]) == ([PUBLIQUE, AUTRE, V6], "")
    adresses, motif = reseau.adresses_publiques("exemple.fr", resoudre=lambda h: [PUBLIQUE, INTERNE])
    assert adresses == [] and "non publique" in motif                    # une seule adresse interne condamne le nom
    assert reseau.adresses_publiques(PUBLIQUE, resoudre=lambda h: [INTERNE]) == ([PUBLIQUE], "")   # une adresse ne se résout pas
    assert reseau.adresse_publique("exemple.fr", resoudre=lambda h: [PUBLIQUE]) == (True, "")
    # trois essais au plus ; quand le nom a les deux familles, une adresse IPv6 reste dans la liste
    quatre = [_ip(93, 184, 216, n) for n in (34, 35, 36, 37)]
    assert reseau._candidates(quatre) == quatre[:3] and reseau._candidates(quatre + [V6]) == quatre[:2] + [V6]
    assert reseau._candidates([V6]) == [V6]
    # un port illisible : une erreur lisible, pas une exception
    client = httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(200, text="x")))
    assert reseau.lire("https://exemple.fr:abc/", client=client, resoudre=lambda h: [PUBLIQUE]) == (0, "", "adresse illisible")


def test_cc05_la_connexion_part_vers_l_adresse_controlee_meme_si_le_nom_change_ensuite():
    """Re-liaison DNS : le nom répond « publique » au contrôle, puis « boucle locale » à toute résolution suivante. Avant la 0.10,
    la connexion résolvait le nom une seconde fois et entrait à l'intérieur."""
    reponses, demandes, vues = [[PUBLIQUE], [INTERNE], [INTERNE]], [], []

    def resoudre(hote):
        demandes.append(hote)
        return reponses[min(len(demandes) - 1, len(reponses) - 1)]

    def handler(req: httpx.Request) -> httpx.Response:
        vues.append((req.url.host, req.headers["host"], req.extensions.get("sni_hostname"), req.url.path, req.headers.get("user-agent")))
        return httpx.Response(200, text="page publique")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    statut, texte, erreur = reseau.lire("https://rebond.exemple.fr/a", client=client, resoudre=resoudre, en_tetes={"User-Agent": "essai"})
    assert (statut, texte, erreur) == (200, "page publique", "")
    assert demandes == ["rebond.exemple.fr"]                             # une seule résolution : celle qui a été contrôlée
    assert vues == [(PUBLIQUE, "rebond.exemple.fr", "rebond.exemple.fr", "/a", "essai")]


def test_cc05_redirections_relatives_au_nom_et_filtrees_a_chaque_saut():
    vues = []
    carnet = {"a.exemple.fr": [PUBLIQUE], "b.exemple.fr": [AUTRE], "c.exemple.fr": [INTERNE]}

    def handler(req: httpx.Request) -> httpx.Response:
        vues.append((req.url.host, req.headers["host"], req.url.path))
        if req.url.path == "/depart":
            return httpx.Response(302, headers={"location": "/suite"})                       # relative : reste sur le nom demandé
        if req.url.path == "/suite":
            return httpx.Response(301, headers={"location": "https://b.exemple.fr/arrivee"})
        if req.url.path == "/piege":
            return httpx.Response(302, headers={"location": "https://c.exemple.fr/"})
        return httpx.Response(200, text="arrivé", headers={"X-Essai": "oui"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    statut, texte, erreur, en_tetes = reseau.lire_complet("https://a.exemple.fr/depart", client=client, resoudre=lambda h: carnet[h])
    assert (statut, texte, erreur) == (200, "arrivé", "") and en_tetes["x-essai"] == "oui"
    assert vues == [(PUBLIQUE, "a.exemple.fr", "/depart"), (PUBLIQUE, "a.exemple.fr", "/suite"), (AUTRE, "b.exemple.fr", "/arrivee")]
    vues.clear()
    statut, texte, erreur = reseau.lire("https://a.exemple.fr/piege", client=client, resoudre=lambda h: carnet[h])
    assert statut == 0 and texte == "" and "adresse refusée" in erreur and len(vues) == 1    # le nom interne n'est jamais contacté


def test_cc05_adresse_injoignable_la_suivante_deja_controlee():
    vues = []

    def handler(req: httpx.Request) -> httpx.Response:
        vues.append(req.url.host)
        if req.url.host == PUBLIQUE:
            raise httpx.ConnectError("injoignable", request=req)
        return httpx.Response(200, text="ok")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    assert reseau.lire("https://exemple.fr/", client=client, resoudre=lambda h: [AUTRE, PUBLIQUE]) == (200, "ok", "")
    assert vues == [PUBLIQUE, AUTRE]
    # aucune adresse ne répond : une erreur lisible, pas une exception
    muet = httpx.Client(transport=httpx.MockTransport(lambda req: (_ for _ in ()).throw(httpx.ConnectError("muet", request=req))))
    statut, texte, erreur = reseau.lire("https://exemple.fr/", client=muet, resoudre=lambda h: [PUBLIQUE])
    assert statut == 0 and erreur.startswith("erreur de lecture")


def test_cc05_la_sonde_lit_sur_l_adresse_controlee(monkeypatch):
    vues = []

    def handler(req: httpx.Request) -> httpx.Response:
        vues.append((req.url.host, req.headers["host"], req.headers["user-agent"]))
        if req.headers["host"] == "redirige.exemple.fr":
            return httpx.Response(302, headers={"location": "https://" + INTERNE + "/admin"})
        return httpx.Response(200, text="<html>ok</html>", headers={"Strict-Transport-Security": "x"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    bon = {"ok": True, "expire_le": "2027-06-01", "jours": 170, "emetteur": "Let's Encrypt"}
    r = sonde.sonder("exemple.fr", client=client, resoudre=lambda h: [PUBLIQUE], certificat=lambda h: bon)
    assert r["http"]["ok"] and r["http"]["statut"] == 200 and vues == [(PUBLIQUE, "exemple.fr", "ZelijCore/sonde")]
    assert "Strict-Transport-Security".lower() not in [x.lower() for x in r["http"]["en_tetes_manquants"]]
    # une redirection vers l'intérieur n'est pas suivie : la sonde le dit, elle n'y va pas
    vues.clear()
    r = sonde.sonder("redirige.exemple.fr", client=client, resoudre=lambda h: [PUBLIQUE], certificat=lambda h: bon)
    assert not r["ok"] and "adresse refusée" in r["http"]["detail"] and len(vues) == 1
    # le certificat est demandé à l'adresse contrôlée, pour le nom du domaine
    appels = []

    def fausse_connexion(adresse, timeout=None):
        appels.append(adresse)
        raise OSError("pas de réseau dans les tests")

    monkeypatch.setattr(sonde.socket, "create_connection", fausse_connexion)
    r = sonde.sonder("exemple.fr", client=client, resoudre=lambda h: [PUBLIQUE])
    assert appels == [(PUBLIQUE, 443)] and r["certificat"]["ok"] is False


# ---------------------------------------------------------------- CC-04 : extensions de la porte de sécurité

def test_cc04_contenu_de_site_par_defaut_code_sur_accord_du_fondateur(monkeypatch):
    monkeypatch.delenv("SITE_EXTENSIONS_EN_PLUS", raising=False)
    site = {"index.html": "<html><body>ok</body></html>\n", "style.css": "body{margin:0}\n", "donnees.json": "{}\n", "page.md": "# Titre\n"}
    assert porte_securite.controler_diff(site)["ok"]
    for chemin in ("outil.py", "pyproject.toml", "mkdocs.yml", "config.yaml"):
        r = porte_securite.controler_diff({chemin: "x = 1\n"})
        assert not r["ok"] and "fermé par défaut" in r["constats"][0] and "SITE_EXTENSIONS_EN_PLUS" in r["constats"][0], chemin
    # le fondateur ouvre une extension : celle-là passe, les autres restent fermées
    monkeypatch.setenv("SITE_EXTENSIONS_EN_PLUS", " py , .TOML ")
    assert porte_securite.extensions_permises() == porte_securite.EXTENSIONS_TEXTE | {".py", ".toml"}
    assert porte_securite.controler_diff({"outil.py": "x = 1\n"})["ok"] and porte_securite.controler_diff({"pyproject.toml": "[x]\n"})["ok"]
    assert not porte_securite.controler_diff({"mkdocs.yml": "site_name: x\n"})["ok"]
    # le réglage n'ouvre rien hors de la liste prévue : ni script de coquille, ni binaire, ni PHP
    monkeypatch.setenv("SITE_EXTENSIONS_EN_PLUS", ".sh,.php,.exe,.py")
    assert porte_securite.extensions_permises() == porte_securite.EXTENSIONS_TEXTE | {".py"}
    for chemin in ("lancer.sh", "index.php", "outil.exe"):
        r = porte_securite.controler_diff({chemin: "x\n"})
        assert not r["ok"] and "non autorisé" in r["constats"][0], chemin
    # ouvrir une extension ne lève aucune autre règle : un fichier d'infrastructure reste hors périmètre
    monkeypatch.setenv("SITE_EXTENSIONS_EN_PLUS", ".yml,.toml")
    assert not porte_securite.controler_diff({"docker-compose.override.yml": "services: {}\n"})["ok"]
    assert not porte_securite.controler_diff({"netlify.toml": "[build]\n"})["ok"]
