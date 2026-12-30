"""Publication : une page écrite par l'agent Croissance devient une proposition sur le site du fondateur, jamais une mise en
ligne directe. Deux canaux : une demande de fusion sur le dépôt GitHub du site (jeton restreint à ce dépôt) ou un brouillon
WordPress (compte auteur, mot de passe d'application). Le dernier geste est au fondateur : il fusionne sur GitHub, ou depuis
le bureau (bouton « Fusionner », ou `PUBLICATION_FUSION=1` : son approbation vaut alors fusion). Le bureau ne fusionne que la
demande qu'il a ouverte lui-même, et seulement si son contenu n'a pas bougé depuis."""
from __future__ import annotations

import base64
import hashlib
import html
import json
import os
import re
from datetime import date
from html.parser import HTMLParser

import httpx

from core import db

_TIMEOUT = httpx.Timeout(40.0)
_API = "https://api.github.com"
ETATS = {"brouillon": "Brouillon", "proposee": "Proposée au site", "fusionnee": "Fusionnée", "en_ligne": "En ligne", "echec": "Échec"}
# Le repère que le fondateur pose dans la page d'index de son site (SITE_INDEX) : chaque nouvelle page y est listée juste après.
REPERE = "<!-- zelij:entrees -->"
# Le repère qui ouvre chaque bloc du fichier des bandeaux (SITE_GABARIT_BANDEAUX) ; ce qui précède le premier est un commentaire libre.
REPERE_BANDEAU = "<!-- zelij:bandeau -->"
ENTREE_DEFAUT = '<li><a href="{{url}}">{{titre}}</a> <small>{{date}}</small></li>'


def configuration() -> dict | None:
    """Le canal vient de l'environnement : dépôt GitHub (SITE_DEPOT + GITHUB_TOKEN) ou WordPress (WP_URL + WP_USER + WP_APP_PASSWORD)."""
    depot, jeton = os.environ.get("SITE_DEPOT", "").strip(), os.environ.get("GITHUB_TOKEN", "").strip()
    if depot and jeton and "/" in depot:
        prefixe = "/" + os.environ.get("SITE_PREFIXE", "/").strip().strip("/")
        return {"canal": "pr", "depot": depot, "jeton": jeton, "prefixe": prefixe if prefixe != "/" else "", "gabarit": os.environ.get("SITE_GABARIT", "_gabarit/page.html"),
                "domaine": os.environ.get("SITE_DOMAINE", "").strip().rstrip("/"),
                "index": os.environ.get("SITE_INDEX", "").strip().lstrip("/"), "entree": os.environ.get("SITE_GABARIT_ENTREE", "_gabarit/entree.html").strip().lstrip("/"),
                "bandeaux": os.environ.get("SITE_GABARIT_BANDEAUX", "_gabarit/bandeaux.html").strip().lstrip("/")}
    url, user, mdp = os.environ.get("WP_URL", "").strip().rstrip("/"), os.environ.get("WP_USER", "").strip(), os.environ.get("WP_APP_PASSWORD", "").strip()
    if url and user and mdp:
        return {"canal": "wordpress", "url": url, "user": user, "mdp": mdp}
    return None


def slug_sur(valeur: str) -> str:
    import unicodedata

    sans_accents = unicodedata.normalize("NFKD", valeur or "").encode("ascii", "ignore").decode()
    v = re.sub(r"[^a-z0-9]+", "-", sans_accents.lower()).strip("-")
    return v[:80] or "page"


def _esc(v) -> str:
    return html.escape(str(v or ""), quote=True)


def rendre_corps(page: dict, jour: date | None = None) -> str:
    """Intro, sections, questions fréquentes, sources datées. Texte échappé : aucun HTML brut ne passe."""
    jour = jour or date.today()
    parties = []
    intro = str(page.get("intro") or "").strip()
    if intro:
        parties.append('<p class="intro">' + "</p><p class=\"intro\">".join(_esc(p.strip()) for p in intro.split("\n") if p.strip()) + "</p>")
    for s in page.get("sections") or []:
        if not isinstance(s, dict):
            continue
        texte = str(s.get("texte") or s.get("text") or "")
        paras = "".join(f"<p>{_esc(p.strip())}</p>" for p in texte.split("\n") if p.strip())
        parties.append(f"<section><h2>{_esc(s.get('h2') or s.get('titre') or '')}</h2>{paras}</section>")
    faq = [f for f in (page.get("faq") or []) if isinstance(f, dict) and f.get("q") and f.get("a")]
    if faq:
        parties.append("<section><h2>Questions fréquentes</h2>" + "".join(f"<h3>{_esc(f['q'])}</h3><p>{_esc(f['a'])}</p>" for f in faq) + "</section>")
    # Une source est une adresse https : tout autre protocole (javascript:, data:…) est écarté, il finirait en lien sur le site public.
    sources = [s for s in (page.get("sources") or []) if isinstance(s, dict) and str(s.get("url") or "").strip().lower().startswith("https://")]
    if sources:
        items = "".join(f'<li><a href="{_esc(s["url"])}" rel="noopener">{_esc(s.get("title") or s.get("titre") or s["url"])}</a></li>' for s in sources)
        parties.append(f"<section><h2>Sources</h2><ul>{items}</ul></section>")
    parties.append(f"<p><small>Faits vérifiés le {jour.strftime('%d/%m/%Y')}.</small></p>")
    return "\n".join(parties)


class _Entrees(HTMLParser):
    """Les éléments frères posés après le repère de la page d'index, dans l'ordre, avec les adresses de leurs liens. La lecture
    s'arrête à la fermeture de la liste qui les contient : le reste de la page n'est jamais compté."""
    _VIDES = frozenset("area base br col embed hr img input link meta source track wbr".split())

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.entrees: list[list[str]] = []
        self._pile: list[str] = []
        self._finie = False

    def handle_starttag(self, tag, attrs):
        if self._finie:
            return
        if tag == "li" and self._pile == ["li"]:            # </li> est facultatif en HTML : un nouvel élément ferme le précédent
            self._pile.clear()
        if not self._pile:
            self.entrees.append([])
        if tag == "a":
            self.entrees[-1].append(dict(attrs).get("href") or "")
        if tag not in self._VIDES:
            self._pile.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if not self._finie and tag not in self._VIDES and self._pile:
            self._pile.pop()

    def handle_endtag(self, tag):
        if self._finie or tag in self._VIDES:
            return
        if tag in self._pile:
            while self._pile.pop() != tag:
                pass
        elif not self._pile or self._pile == ["li"]:        # la liste elle-même se ferme
            self._finie = True


def rang_entree(index: str | None, slug: str) -> int | None:
    """Combien d'entrées plus anciennes que cette page la page d'index contient (la plus récente est en tête). Une page déjà listée
    garde son rang, même si d'autres sont arrivées depuis. `None` : pas de page d'index, ou pas de repère."""
    if not index or REPERE not in index:
        return None
    lecteur = _Entrees()
    lecteur.feed(index.split(REPERE, 1)[1])
    lecteur.close()
    for i, liens in enumerate(lecteur.entrees):
        for lien in liens:
            chemin = re.split(r"[?#]", lien, maxsplit=1)[0].removesuffix("index.html").rstrip("/")
            if chemin.rsplit("/", 1)[-1] == slug:
                return len(lecteur.entrees) - 1 - i
    return len(lecteur.entrees)


def choisir_bandeau(fichier: str | None, index: str | None, slug: str) -> str:
    """Le bandeau d'une page, pris à tour de rôle dans le fichier du site : le premier bloc va à l'entrée la plus ancienne. Sans page
    d'index utilisable, l'empreinte du slug tranche : une même page retrouve toujours le même bloc. Chaque bloc est inséré tel quel,
    crédit et licence compris. Vide si le site ne fournit aucun bloc."""
    blocs = [b.strip() for b in (fichier or "").split(REPERE_BANDEAU)[1:] if b.strip()]
    if not blocs:
        return ""
    rang = rang_entree(index, slug)
    if rang is None:
        rang = int(hashlib.sha256(slug.encode("utf-8")).hexdigest(), 16)
    return blocs[rang % len(blocs)]


def rendre_page(gabarit: str | None, page: dict, *, url: str, jour: date | None = None, bandeau: str = "") -> str:
    """Avec un gabarit du site (`{{titre}}`, `{{description}}`, `{{h1}}`, `{{corps}}`, `{{url}}`, `{{date}}`, `{{bandeau}}`) ; sinon une
    page autonome sobre. Le bandeau vient du dépôt du site, comme le gabarit : il n'est pas échappé."""
    jour = jour or date.today()
    champs = {"titre": _esc(page.get("title")), "description": _esc(page.get("meta_description")), "h1": _esc(page.get("h1") or page.get("title")),
              "corps": rendre_corps(page, jour), "url": _esc(url), "date": jour.isoformat()}
    if gabarit and "{{corps}}" in gabarit:
        out = gabarit.replace("{{bandeau}}", bandeau)       # avant les textes de la page : eux ne peuvent pas appeler un bandeau
        for k, v in champs.items():
            out = out.replace("{{" + k + "}}", v)
        return out
    return ("<!doctype html>\n<html lang=\"fr\">\n<head>\n<meta charset=\"utf-8\">\n<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
            f"<title>{champs['titre']}</title>\n<meta name=\"description\" content=\"{champs['description']}\">\n<link rel=\"canonical\" href=\"{champs['url']}\">\n"
            "</head>\n<body>\n<main>\n" f"<h1>{champs['h1']}</h1>\n{champs['corps']}\n</main>\n</body>\n</html>\n")


def inserer_entree(index: str, gabarit: str | None, page: dict, *, url: str, jour: date | None = None) -> str | None:
    """La page d'index avec l'entrée de la nouvelle page, posée juste après le repère. `None` : repère absent, ou page déjà listée.
    Gabarit d'entrée du site (`{{titre}}`, `{{url}}`, `{{description}}`, `{{date}}`, `{{date_iso}}`) ; sinon un élément de liste sobre."""
    if REPERE not in index or f'"{_esc(url)}"' in index:
        return None
    jour = jour or date.today()
    champs = {"titre": _esc(page.get("title") or page.get("h1")), "description": _esc(page.get("meta_description")), "url": _esc(url),
              "date": jour.strftime("%d/%m/%Y"), "date_iso": jour.isoformat()}
    ligne = gabarit.strip() if gabarit and "{{url}}" in gabarit else ENTREE_DEFAUT
    for k, v in champs.items():
        ligne = ligne.replace("{{" + k + "}}", v)
    return index.replace(REPERE, REPERE + "\n" + ligne, 1)


def fusion_automatique() -> bool:
    """`PUBLICATION_FUSION=1` : l'approbation de la décision de publication vaut fusion. Absent : le fondateur fusionne lui-même."""
    return os.environ.get("PUBLICATION_FUSION", "").strip().lower() in ("1", "oui", "true")


# ---------------------------------------------------------------- registre des publications

def enregistrer_brouillon(c: db.Connexion, org_id: str, page: dict, *, par: str) -> str:
    from core.gouvernance import journaliser

    titre = str(page.get("title") or page.get("h1") or "Page sans titre")[:200]
    pid = db.nouvel_id()
    c.executer("INSERT INTO publications (id, org_id, slug, titre, canal, page, etat, cree_le) VALUES (?,?,?,?,?,?,?,?)",
               (pid, org_id, slug_sur(page.get("slug") or titre), titre, (configuration() or {}).get("canal", ""), json.dumps(page, ensure_ascii=False)[:60000],
                "brouillon", db.maintenant()))
    journaliser(c, org_id, par, "publication.brouillon", pid, titre)
    return pid


def lire(c: db.Connexion, org_id: str, pub_id: str) -> dict | None:
    r = c.une("SELECT * FROM publications WHERE id = ? AND org_id = ?", (pub_id, org_id))
    if r:
        try:
            r["page_dict"] = json.loads(r["page"] or "{}")
        except ValueError:
            r["page_dict"] = {}
        r["etat_libelle"] = ETATS.get(r["etat"], r["etat"])
    return r


def liste(c: db.Connexion, org_id: str, limite: int = 30) -> list[dict]:
    rows = c.lignes("SELECT * FROM publications WHERE org_id = ? ORDER BY cree_le DESC LIMIT ?", (org_id, limite))
    for r in rows:
        r["etat_libelle"] = ETATS.get(r["etat"], r["etat"])
    return rows


# ---------------------------------------------------------------- canaux

def _gh(jeton: str) -> dict:
    return {"Authorization": f"Bearer {jeton}", "Accept": "application/vnd.github+json", "User-Agent": "zelij-core"}


def _fichier_du_site(client: httpx.Client, h: dict, depot: str, chemin: str, branche: str) -> tuple[str | None, str | None]:
    """(texte, empreinte GitHub) d'un fichier du dépôt du site, ou (None, None) s'il est absent, vide ou illisible."""
    r = client.get(f"{_API}/repos/{depot}/contents/{chemin}", headers=h, params={"ref": branche})
    if r.status_code != 200 or not r.json().get("content"):
        return None, None
    return base64.b64decode(r.json()["content"]).decode("utf-8", errors="replace"), r.json().get("sha")


def publier_par_pr(conf: dict, pub: dict, *, client: httpx.Client | None = None) -> dict:
    """Branche `agents/<slug>`, fichier `<prefixe>/<slug>/index.html`, demande de fusion. Rien n'est fusionné."""
    propre = client is None
    client = client or httpx.Client(timeout=_TIMEOUT)
    h = _gh(conf["jeton"])
    depot, slug = conf["depot"], pub["slug"]
    try:
        r = client.get(f"{_API}/repos/{depot}", headers=h)
        if r.status_code != 200:
            return {"ok": False, "detail": f"dépôt inaccessible ({r.status_code}) : jeton restreint à ce dépôt ?"}
        principale = r.json().get("default_branch") or "main"
        r = client.get(f"{_API}/repos/{depot}/git/ref/heads/{principale}", headers=h)
        if r.status_code != 200:
            return {"ok": False, "detail": f"branche {principale} introuvable ({r.status_code})"}
        sha = r.json()["object"]["sha"]
        gabarit, _ = _fichier_du_site(client, h, depot, conf["gabarit"], principale)
        index, sha_index = _fichier_du_site(client, h, depot, conf["index"], principale) if conf.get("index") else (None, None)
        note, bandeau = "", ""
        if gabarit and "{{bandeau}}" in gabarit:
            blocs, _ = _fichier_du_site(client, h, depot, conf["bandeaux"], principale) if conf.get("bandeaux") else (None, None)
            bandeau = choisir_bandeau(blocs, index, slug)
            if not bandeau:
                note = f" ; page sans photo d'en-tête (aucun bloc {REPERE_BANDEAU} dans {conf.get('bandeaux') or 'SITE_GABARIT_BANDEAUX'})"
        chemin = f"{conf['prefixe'].strip('/')}/{slug}/index.html".lstrip("/")
        url = f"{conf['domaine']}/{chemin.removesuffix('index.html')}" if conf.get("domaine") else "/" + chemin.removesuffix("index.html")
        contenu = rendre_page(gabarit, pub["page_dict"], url=url, bandeau=bandeau)
        branche = f"agents/{slug}-{pub['id'][:6]}"
        r = client.post(f"{_API}/repos/{depot}/git/refs", headers=h, json={"ref": f"refs/heads/{branche}", "sha": sha})
        if r.status_code not in (200, 201):
            return {"ok": False, "detail": f"création de branche refusée ({r.status_code})"}
        r = client.put(f"{_API}/repos/{depot}/contents/{chemin}", headers=h,
                       json={"message": f"Page proposée par l'agent Croissance : {pub['titre'][:80]}", "branch": branche,
                             "content": base64.b64encode(contenu.encode("utf-8")).decode()})
        if r.status_code not in (200, 201):
            return {"ok": False, "detail": f"écriture du fichier refusée ({r.status_code})"}
        # La tête de la branche après le dernier fichier écrit : c'est elle, et elle seule, que le bureau acceptera de fusionner.
        tete = str((r.json().get("commit") or {}).get("sha") or "")
        if conf.get("index"):
            if index is None:
                note += f" ; page d'index {conf['index']} introuvable, non modifiée"
            else:
                entree, _ = _fichier_du_site(client, h, depot, conf["entree"], principale)
                nouveau = inserer_entree(index, entree, pub["page_dict"], url=url)
                if nouveau is None:
                    note += f" ; {conf['index']} inchangé (repère {REPERE} absent, ou page déjà listée)"
                else:
                    r = client.put(f"{_API}/repos/{depot}/contents/{conf['index']}", headers=h,
                                   json={"message": f"Entrée d'index : {pub['titre'][:80]}", "branch": branche, "sha": sha_index,
                                         "content": base64.b64encode(nouveau.encode("utf-8")).decode()})
                    if r.status_code in (200, 201):
                        tete = str((r.json().get("commit") or {}).get("sha") or "")
                        note += f" ; entrée ajoutée dans {conf['index']}"
                    else:
                        note += f" ; {conf['index']} non modifié (écriture refusée, {r.status_code})"
        corps = (f"Page proposée par l'agent Croissance, à relire avant fusion. Chemin : `{chemin}`.\n\n"
                 f"{pub['page_dict'].get('meta_description', '')}\n\nSources citées : {len(pub['page_dict'].get('sources') or [])}. "
                 "Rien n'est en ligne tant que cette demande n'est pas fusionnée.")
        r = client.post(f"{_API}/repos/{depot}/pulls", headers=h, json={"title": f"Page : {pub['titre'][:90]}", "head": branche, "base": principale, "body": corps})
        if r.status_code not in (200, 201):
            return {"ok": False, "detail": f"demande de fusion refusée ({r.status_code})"}
        return {"ok": True, "url": r.json().get("html_url", ""), "tete": tete, "detail": f"demande de fusion n° {r.json().get('number')} sur {depot}{note}"}
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        return {"ok": False, "detail": f"GitHub injoignable : {str(exc)[:160]}"}
    finally:
        if propre:
            client.close()


def fusionner_pr(conf: dict, pub: dict, *, client: httpx.Client | None = None) -> dict:
    """Fusionne la demande que le bureau a ouverte pour cette page. Quatre contrôles, tous relus chez GitHub au moment du geste :
    la demande est ouverte ; sa branche est celle que le bureau a créée, dans ce dépôt, vers la branche principale ; sa tête est
    celle que le bureau a écrite (rien n'y a été ajouté depuis) ; elle ne touche que la page et, s'il y en a une, la page d'index."""
    m = re.search(r"/pull/(\d+)$", pub.get("reference") or "")
    if not m:
        return {"ok": False, "detail": "aucune demande de fusion connue pour cette page"}
    if not pub.get("tete"):
        return {"ok": False, "detail": "demande ouverte avant cette version : son contenu n'a pas été relevé, fusionnez-la sur GitHub"}
    propre = client is None
    client = client or httpx.Client(timeout=_TIMEOUT)
    h, depot, numero = _gh(conf["jeton"]), conf["depot"], m.group(1)
    try:
        r = client.get(f"{_API}/repos/{depot}/pulls/{numero}", headers=h)
        if r.status_code != 200:
            return {"ok": False, "detail": f"demande de fusion illisible ({r.status_code})"}
        pr = r.json()
        tete, base = pr.get("head") or {}, pr.get("base") or {}
        if pr.get("state") != "open":
            return {"ok": False, "detail": "la demande n'est plus ouverte (déjà fusionnée ou fermée)"}
        attendue = f"agents/{pub['slug']}-{pub['id'][:6]}"
        if (tete.get("ref") != attendue or str((tete.get("repo") or {}).get("full_name") or "").lower() != depot.lower()
                or base.get("ref") != ((base.get("repo") or {}).get("default_branch") or "main")):
            return {"ok": False, "detail": "cette demande n'est pas celle que le bureau a ouverte pour cette page"}
        if tete.get("sha") != pub["tete"]:
            return {"ok": False, "detail": "le contenu de la demande a changé depuis la proposition : relisez-la et fusionnez-la sur GitHub"}
        r = client.get(f"{_API}/repos/{depot}/pulls/{numero}/files", headers=h, params={"per_page": 100})
        if r.status_code != 200:
            return {"ok": False, "detail": f"fichiers de la demande illisibles ({r.status_code})"}
        permis = {f"{conf['prefixe'].strip('/')}/{pub['slug']}/index.html".lstrip("/")} | ({conf["index"]} if conf.get("index") else set())
        fichiers = r.json() if isinstance(r.json(), list) else []
        if not fichiers or any(f.get("filename") not in permis or f.get("status") not in ("added", "modified") for f in fichiers):
            return {"ok": False, "detail": "la demande touche autre chose que la page et la page d'index"}
        # « sha » : GitHub refuse lui-même la fusion si la tête a bougé entre la lecture et le geste.
        r = client.put(f"{_API}/repos/{depot}/pulls/{numero}/merge", headers=h, json={"sha": pub["tete"], "merge_method": "merge"})
        if r.status_code != 200 or not r.json().get("merged"):
            return {"ok": False, "detail": f"fusion refusée par GitHub ({r.status_code}) : conflit, protection de branche ou jeton sans droit d'écriture"}
        return {"ok": True, "url": pub["reference"], "detail": f"demande de fusion n° {numero} fusionnée sur {depot} ; reste la mise en ligne"}
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        return {"ok": False, "detail": f"GitHub injoignable : {str(exc)[:160]}"}
    finally:
        if propre:
            client.close()


def publier_wordpress(conf: dict, pub: dict, *, client: httpx.Client | None = None) -> dict:
    propre = client is None
    client = client or httpx.Client(timeout=_TIMEOUT)
    page = pub["page_dict"]
    jeton = base64.b64encode(f"{conf['user']}:{conf['mdp']}".encode()).decode()
    charge = {"title": pub["titre"], "slug": pub["slug"], "status": "draft", "content": rendre_corps(page), "excerpt": str(page.get("meta_description") or "")[:300],
              "comment_status": "closed"}
    try:
        r = client.post(f"{conf['url']}/wp-json/wp/v2/posts", headers={"Authorization": f"Basic {jeton}", "Accept": "application/json"}, json=charge)
        if r.status_code not in (200, 201):
            return {"ok": False, "detail": f"WordPress a refusé ({r.status_code})"}
        return {"ok": True, "url": r.json().get("link", ""), "detail": f"brouillon WordPress n° {r.json().get('id')}"}
    except (httpx.HTTPError, ValueError) as exc:
        return {"ok": False, "detail": f"WordPress injoignable : {str(exc)[:160]}"}
    finally:
        if propre:
            client.close()


def publier(c: db.Connexion, org_id: str, pub_id: str, *, par: str, client: httpx.Client | None = None) -> dict:
    """Exécute la décision du fondateur : la page part vers le site, comme proposition. L'état et le détail sont enregistrés."""
    from core.gouvernance import journaliser

    pub = lire(c, org_id, pub_id)
    if pub is None:
        return {"ok": False, "detail": "publication introuvable"}
    conf = configuration()
    if conf is None:
        res = {"ok": False, "detail": "aucun canal de publication configuré (SITE_DEPOT + GITHUB_TOKEN, ou WP_URL + WP_USER + WP_APP_PASSWORD)"}
    elif conf["canal"] == "pr":
        res = publier_par_pr(conf, pub, client=client)
    else:
        res = publier_wordpress(conf, pub, client=client)
    etat = "proposee" if res.get("ok") else "echec"
    c.executer("UPDATE publications SET etat = ?, canal = ?, reference = ?, detail = ?, tete = ?, publie_le = ? WHERE id = ? AND org_id = ?",
               (etat, (conf or {}).get("canal", ""), res.get("url", ""), res.get("detail", "")[:400], str(res.get("tete") or "")[:64],
                db.maintenant() if res.get("ok") else None, pub_id, org_id))
    journaliser(c, org_id, par, f"publication.{etat}", pub_id, res.get("detail", "")[:160])
    return res


def fusionner(c: db.Connexion, org_id: str, pub_id: str, *, par: str, client: httpx.Client | None = None) -> dict:
    """Le geste du fondateur, depuis le bureau : la demande proposée pour cette page est fusionnée. Un refus laisse la page « proposée »."""
    from core.gouvernance import journaliser

    pub = lire(c, org_id, pub_id)
    conf = configuration()
    if pub is None:
        return {"ok": False, "detail": "publication introuvable"}
    if conf is None or conf["canal"] != "pr" or pub["canal"] != "pr" or pub["etat"] != "proposee":
        res = {"ok": False, "detail": "seule une page proposée par demande de fusion peut être fusionnée"}
    else:
        res = fusionner_pr(conf, pub, client=client)
    if res.get("ok"):
        c.executer("UPDATE publications SET etat = 'fusionnee', detail = ? WHERE id = ? AND org_id = ?", (res["detail"][:400], pub_id, org_id))
    journaliser(c, org_id, par, "publication.fusionnee" if res.get("ok") else "publication.fusion_refusee", pub_id, res.get("detail", "")[:160])
    return res
