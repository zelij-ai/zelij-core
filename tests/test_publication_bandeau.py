"""Une photo d'en-tête par page : le bloc vient d'un fichier du site, à tour de rôle, avec son crédit, sans modèle de langage."""
import base64
import json

import httpx
import pytest

from core import publication

PAGE = {"title": "Une actu", "meta_description": "Le point.", "h1": "Une actu", "intro": "Texte."}
GABARIT = "<title>{{titre}}</title><article><h1>{{h1}}</h1>{{bandeau}}{{corps}}</article>"
BLOCS = [f'<figure><img src="../images/{n}.jpg" alt="Photo {n}" width="1600" height="426"><figcaption>Photo : Auteur {n}, <a href="https://creativecommons.org/licenses/by-sa/4.0/">CC BY-SA 4.0</a></figcaption></figure>'
         for n in range(3)]
FICHIER = "Photos du site, la première va à la plus ancienne actu.\n" + "".join(f"{publication.REPERE_BANDEAU}\n{b}\n" for b in BLOCS)


def _index(slugs, forme="{s}/"):
    entrees = "".join(f'<li>\n<a href="{forme.format(s=s)}">Actu <b>{s}</b></a>\n<p>Publié<br>hier <img src="x.jpg"></p>\n</li>\n' for s in slugs)
    return f"<nav><ul><li><a href='menu/'>Menu</a></li></ul></nav><ul>\n{publication.REPERE}\n{entrees}</ul><section><p>Suite</p><ul><li><a href='autre/'>Autre</a></li></ul></section>"


def test_rotation_sur_plus_d_actus_que_de_blocs():
    parues: list[str] = []
    choisis = []
    for n in range(8):
        choisis.append(publication.choisir_bandeau(FICHIER, _index(parues), f"actu-{n}"))
        parues.insert(0, f"actu-{n}")
    assert choisis == [BLOCS[n % 3] for n in range(8)]


@pytest.mark.parametrize("forme", ["{s}/", "/{s}/", "https://exemple.fr/blog/{s}/", "/{s}/index.html", "{s}/?v=2#haut"])
def test_republier_ne_change_pas_la_photo(forme):
    avant = publication.choisir_bandeau(FICHIER, _index(["a"], forme), "b")
    apres = publication.choisir_bandeau(FICHIER, _index(["d", "c", "b", "a"], forme), "b")
    assert avant == apres == BLOCS[1]


def test_le_comptage_ne_sort_pas_de_la_liste():
    assert publication.rang_entree(_index([]), "x") == 0
    assert publication.rang_entree(_index(["b", "a"]), "x") == 2                              # ni le menu, ni la section qui suit
    assert publication.rang_entree(f"<ul>{publication.REPERE}<li><a href='b/'>B</a><li><a href='a/'>A</a></ul><p>x</p>", "x") == 2   # </li> omis
    articles = f"<div>{publication.REPERE}<article><ul><li>un</li><li>deux</li></ul></article><article>x</article></div><p>y</p>"
    assert publication.rang_entree(articles, "x") == 2                                        # une liste dans une entrée ne compte pas
    assert publication.rang_entree("<ul></ul>", "x") is None and publication.rang_entree(None, "x") is None


def test_sans_page_d_index_le_choix_est_stable():
    choix = {s: publication.choisir_bandeau(FICHIER, None, s) for s in (f"actu-{n}" for n in range(30))}
    assert all(publication.choisir_bandeau(FICHIER, "<ul></ul>", s) == b for s, b in choix.items())
    assert set(choix.values()) == set(BLOCS)


@pytest.mark.parametrize("fichier", [None, "", "commentaire sans bloc", f"{publication.REPERE_BANDEAU}\n  \n"])
def test_fichier_absent_ou_vide(fichier):
    assert publication.choisir_bandeau(fichier, _index(["a"]), "b") == ""


def test_la_page_ne_peut_pas_appeler_un_bandeau():
    page = {**PAGE, "intro": "Texte {{bandeau}} <script>"}
    rendu = publication.rendre_page(GABARIT, page, url="/x/", bandeau=BLOCS[0])
    assert rendu.count(BLOCS[0]) == 1 and "<script>" not in rendu


def _publier(fichiers: dict, *, index="index.html"):
    """Publie PAGE sur un GitHub de test qui contient `fichiers` ; rend (résultat, page écrite, chemins lus)."""
    ecrits, lus = {}, []

    def handler(req: httpx.Request) -> httpx.Response:
        p = req.url.path
        if "/contents/" in p:
            chemin = p.split("/contents/", 1)[1]
            if req.method == "PUT":
                ecrits[chemin] = base64.b64decode(json.loads(req.content)["content"]).decode("utf-8")
                return httpx.Response(201, json={"commit": {"sha": "tete"}})
            lus.append(chemin)
            if chemin not in fichiers:
                return httpx.Response(404, json={})
            return httpx.Response(200, json={"content": base64.b64encode(fichiers[chemin].encode("utf-8")).decode(), "sha": "blob"})
        if p.endswith("/git/ref/heads/main"):
            return httpx.Response(200, json={"object": {"sha": "base"}})
        if p.endswith("/git/refs"):
            return httpx.Response(201, json={})
        if p.endswith("/pulls"):
            return httpx.Response(201, json={"number": 7, "html_url": "https://github.com/f/s/pull/7"})
        return httpx.Response(200, json={"default_branch": "main"})

    conf = {"depot": "f/s", "jeton": "x", "prefixe": "", "gabarit": "_gabarit/page.html", "domaine": "", "index": index,
            "entree": "_gabarit/entree.html", "bandeaux": "_gabarit/bandeaux.html"}
    pub = {"id": "abcdef123", "slug": "une-actu", "titre": "Une actu", "page_dict": PAGE}
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        res = publication.publier_par_pr(conf, pub, client=client)
    return res, ecrits["une-actu/index.html"], lus


def test_publication_de_bout_en_bout_avec_credit():
    res, page, _ = _publier({"_gabarit/page.html": GABARIT, "_gabarit/bandeaux.html": FICHIER, "index.html": _index(["b", "a"])})
    assert res["ok"] and BLOCS[2] in page and "{{" not in page
    assert "Photo : Auteur 2" in page and "creativecommons.org/licenses/by-sa/4.0/" in page     # le crédit et la licence suivent la photo
    assert "entrée ajoutée dans index.html" in res["detail"] and "sans photo" not in res["detail"]


def test_fichier_absent_la_page_part_sans_variable_visible():
    res, page, _ = _publier({"_gabarit/page.html": GABARIT, "index.html": _index(["a"])})
    assert res["ok"] and "{{" not in page and "<figure>" not in page
    assert "sans photo d'en-tête" in res["detail"] and "entrée ajoutée" in res["detail"]


def test_gabarit_ancien_inchange():
    ancien = GABARIT.replace("{{bandeau}}", "")
    res, page, lus = _publier({"_gabarit/page.html": ancien, "_gabarit/bandeaux.html": FICHIER}, index="")
    assert res["ok"] and "<figure>" not in page and res["detail"] == "demande de fusion n° 7 sur f/s"
    assert lus == ["_gabarit/page.html"]                                                       # aucune lecture de plus


def test_reglage_du_fichier(monkeypatch):
    monkeypatch.setenv("SITE_DEPOT", "f/s")
    monkeypatch.setenv("GITHUB_TOKEN", "x")
    monkeypatch.delenv("SITE_GABARIT_BANDEAUX", raising=False)
    assert publication.configuration()["bandeaux"] == "_gabarit/bandeaux.html"
    monkeypatch.setenv("SITE_GABARIT_BANDEAUX", "/photos/blocs.html")
    assert publication.configuration()["bandeaux"] == "photos/blocs.html"
