"""Porte de sécurité déterministe (gratuite, sans tokens) : ce qui doit être vrai avant qu'une proposition de code parte ou
qu'une mise en ligne se fasse. Pas une opinion : des règles. Secrets et motifs interdits dans le diff, fichiers interdits
(nouveau service, infrastructure), taille du diff, dépendances connues vulnérables (base OSV, requête réseau, sans rien
installer), en-têtes de sécurité et certificat à l'arrivée. Un rouge bloque ; le Bâtisseur corrige ou explique."""
from __future__ import annotations

import os
import re
from collections import Counter
from html.parser import HTMLParser
from pathlib import PurePosixPath

import httpx

LIGNES_MAX = 300
OCTETS_MAX = 400_000
INTERDITS_CHEMINS = ("Dockerfile", "docker-compose.yml", "docker-compose.yaml", ".env", ".github/workflows/", "systemd/", ".service", "Caddyfile", "nginx.conf",
                     "netlify.toml", "vercel.json", "wrangler.toml", "render.yaml", "fly.toml")
# Variantes que les outils chargent d'eux-mêmes : compose.yaml, docker-compose.override.yml, Dockerfile.prod…
INTERDITS_MOTIF = re.compile(r"(^|/)((docker-)?compose[\w.-]*\.ya?ml|dockerfile[\w.-]*)$", re.I)
# Ce qu'un agent peut proposer sans réglage : le contenu d'un site, que les règles ci-dessous savent lire.
EXTENSIONS_TEXTE = {".html", ".htm", ".css", ".js", ".mjs", ".json", ".md", ".txt", ".xml", ".svg", ".csv", ".webmanifest"}
# Du code ou de la configuration que ces règles ne savent pas analyser (un script Python, un fichier YAML lu par un outil) :
# fermé par défaut depuis la 0.10 (audit du 26/10, CC-04), ouvert extension par extension par le fondateur avec
# SITE_EXTENSIONS_EN_PLUS=.py,.toml dans .env. Rien d'autre que cette liste ne s'ouvre, quel que soit le réglage.
EXTENSIONS_SUR_ACCORD = {".py", ".toml", ".yml", ".yaml"}
# Règles de texte. Toutes sont écrites pour un temps proportionnel à la taille du fichier : quantificateurs possessifs (*+, ++, ?+),
# donc aucun retour arrière, même sur un contenu fabriqué pour ralentir le serveur. Les balises HTML ne sont plus cherchées par
# expression régulière : un analyseur les lit (voir _Balises), ce qui voit aussi les attributs sans guillemets.
MOTIFS_SECRETS = [
    (re.compile(r"sk-ant-[A-Za-z0-9_-]{10,}"), "clé d'API Anthropic"),
    (re.compile(r"-----BEGIN (RSA |EC |OPENSSH |)PRIVATE KEY-----"), "clé privée"),
    # tous les préfixes de jetons GitHub : personnel (ghp_, github_pat_), OAuth (gho_), utilisateur (ghu_), installation (ghs_), rafraîchissement (ghr_)
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{20,}\b|\bgithub_pat_[A-Za-z0-9_]{20,}\b"), "jeton GitHub"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "clé AWS"),
    (re.compile(r"\b(sk|rk)_(live|test)_[A-Za-z0-9]{10,}\b"), "clé Stripe"),
    (re.compile(r"(password|mot_de_passe|passwd|secret)\s*+[:=]\s*+['\"][^'\"]{6,}+['\"]", re.I), "mot de passe ou secret en clair"),
    # Une adresse externe s'écrit « https://… », « http://… » ou, sans protocole, « //… » : les trois formes sont reconnues.
    (re.compile(r"\b(?:fetch|XMLHttpRequest|navigator\.sendBeacon|new\s++WebSocket|import)\s*+\(?+\s*+[\"'`](?:https?:)?//", re.I), "appel réseau vers un domaine externe dans le code"),
    (re.compile(r"[\"'](?:preinstall|install|postinstall|prepare)[\"']\s*+:", re.I), "script exécuté à l'installation des dépendances (npm)"),
    # Ce qu'une page n'a pas à contenir quand elle est proposée par un agent : le fondateur peut l'ajouter lui-même s'il le veut.
    (re.compile(r"[\"'`]\s*+(?:javascript|vbscript)\s*+:", re.I), "lien ou source en javascript:"),
    (re.compile(r"\b(?:eval|atob|unescape)\s*+\(|\bnew\s++Function\s*+\(|\bdocument\.cookie\b|\bdocument\.write\s*+\(", re.I), "code dynamique ou lecture des cookies (eval, atob, new Function, document.cookie)"),
    (re.compile(r"\blocation(?:\.href)?+\s*+=\s*+[\"'`](?:https?:)?//|\blocation\.(?:replace|assign)\s*+\(\s*+[\"'`](?:https?:)?//", re.I), "redirection vers un domaine externe"),
    (re.compile(r"url\(\s*+[\"']?+(?:https?:)?//(?!fonts\.(?:gstatic|googleapis)\.com/)", re.I), "ressource CSS chargée depuis un autre domaine"),
    (re.compile(r"@import\s++(?:url\(\s*+)?+[\"']?+(?:https?:)?//(?!fonts\.googleapis\.com/)", re.I), "feuille de style importée depuis un autre domaine"),
]
# jsDelivr n'est admis que pour les paquets npm (/npm/) : son chemin /gh/ sert n'importe quel dépôt GitHub.
_CDN_SCRIPTS = ("cdn.jsdelivr.net/npm/", "cdnjs.cloudflare.com/", "unpkg.com/")
_CDN_LIENS = _CDN_SCRIPTS + ("fonts.googleapis.com/", "fonts.gstatic.com/")
_ATTRIBUTS_ADRESSE = ("href", "src", "action", "formaction", "xlink:href", "data", "poster", "background", "ping", "manifest")
_BLANCS = re.compile(r"[\x00-\x20]+")
# Audit du 26/10 (C-06) : un script ou une feuille de style pris sur un CDN admis doit désigner une version exacte (x.y.z dans
# l'adresse, pas « latest » ni une version flottante) et porter une empreinte `integrity`, sinon le CDN peut servir autre chose
# demain. Google Fonts reste admis sans empreinte : sa feuille de style est générée par navigateur, une empreinte est impossible ;
# décision documentée dans SECURITY.md.
_VERSION_EXACTE = re.compile(r"(@v?\d+\.\d+\.\d+[^/]*/|/\d+\.\d+\.\d+/)")
_POLICES = ("fonts.googleapis.com/", "fonts.gstatic.com/")


def _adresse(valeur: str | None) -> str:
    """L'adresse telle qu'un navigateur la lit : sans blancs ni caractères de contrôle, en minuscules, barres obliques droites."""
    return _BLANCS.sub("", valeur or "").lower().replace("\\", "/")


def _externe(valeur: str | None, admis: tuple = ()) -> bool:
    v = _adresse(valeur)
    if v.startswith("//"):
        reste = v[2:]
    elif v.startswith(("http://", "https://")):
        reste = v.split("//", 1)[1]
    else:
        return False
    if "/" not in reste:
        reste += "/"                # « https://fonts.gstatic.com » sans chemin désigne le même hôte que « https://fonts.gstatic.com/ »
    return not (admis and reste.startswith(admis))


def _active(valeur: str | None) -> bool:
    return _adresse(valeur).startswith(("javascript:", "vbscript:", "data:text/html"))


class _Balises(HTMLParser):
    """Lit les balises d'un fichier comme un navigateur les lirait (attributs avec ou sans guillemets, entités décodées) et
    relève ce qu'une proposition d'agent ne doit pas contenir. Temps proportionnel à la taille."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.constats: list[str] = []

    def _noter(self, libelle: str) -> None:
        if libelle not in self.constats:
            self.constats.append(libelle)

    def _cdn_epingle(self, adresse: str | None, integrity: str | None, quoi: str) -> None:
        """Un fichier pris sur un CDN admis : version exacte dans l'adresse et empreinte `integrity`, sinon constat (C-06)."""
        if not _VERSION_EXACTE.search(_adresse(adresse)):
            self._noter(f"{quoi} sans version exacte (x.y.z) dans son adresse")
        if not (integrity or "").strip():
            self._noter(f"{quoi} sans attribut integrity")

    def handle_starttag(self, tag, attrs):
        a = {str(k).lower(): (v or "") for k, v in attrs}
        if any(_active(a.get(n)) for n in _ATTRIBUTS_ADRESSE):
            self._noter("lien ou source en javascript:")
        if tag == "script" and _externe(a.get("src"), _CDN_SCRIPTS):
            self._noter("script tiers chargé depuis un domaine inconnu")
        elif tag == "script" and _externe(a.get("src")):
            self._cdn_epingle(a.get("src"), a.get("integrity"), "script de CDN")
        if tag == "link" and _externe(a.get("href"), _CDN_LIENS):
            self._noter("ressource tierce liée depuis un domaine inconnu")
        elif tag == "link" and _externe(a.get("href")) and not _externe(a.get("href"), _CDN_SCRIPTS):
            self._cdn_epingle(a.get("href"), a.get("integrity"), "ressource de CDN")
        if tag in ("iframe", "frame", "embed", "object") and (_externe(a.get("src")) or _externe(a.get("data"))):
            self._noter("cadre ou objet tiers embarqué (iframe, embed, object)")
        if (tag == "form" and _externe(a.get("action"))) or _externe(a.get("formaction")):
            self._noter("formulaire qui envoie vers un domaine externe")
        if tag in ("img", "video", "audio", "source", "track", "input", "image", "use", "feimage"):
            adresses = [a.get("src"), a.get("poster"), a.get("href"), a.get("xlink:href")] + [c.strip().split(" ")[0] for c in a.get("srcset", "").split(",")]
            if any(_externe(x) for x in adresses):
                self._noter("image ou média chargé depuis un autre domaine (utiliser un chemin relatif)")
        if tag == "meta" and a.get("http-equiv", "").strip().lower() == "refresh":
            self._noter("redirection automatique (meta refresh)")
        if tag == "base" and a.get("href"):
            self._noter("balise base : elle détourne toutes les adresses relatives de la page")


def constats_balises(contenu: str) -> list[str]:
    analyseur = _Balises()
    try:
        analyseur.feed(contenu)
        analyseur.close()
    except Exception:  # noqa: BLE001 — un fichier que l'analyseur ne sait pas lire n'est pas proposé
        return analyseur.constats + ["contenu illisible par l'analyseur HTML"]
    return analyseur.constats


EN_TETES_ATTENDUS = ("strict-transport-security", "x-content-type-options", "content-security-policy", "referrer-policy")
OSV = "https://api.osv.dev/v1/querybatch"


def _chemin_sur(chemin: str) -> str | None:
    p = PurePosixPath((chemin or "").replace("\\", "/"))
    if not str(p) or p.is_absolute() or ".." in p.parts or str(p).startswith("."):
        return None
    return str(p)


def extensions_permises() -> set[str]:
    """Les extensions qu'un agent peut proposer : le contenu d'un site, plus celles que le fondateur a ouvertes dans .env
    (SITE_EXTENSIONS_EN_PLUS, séparées par des virgules), prises seulement dans EXTENSIONS_SUR_ACCORD."""
    demandees = {("." + x.strip().lower().lstrip(".")) for x in os.environ.get("SITE_EXTENSIONS_EN_PLUS", "").split(",") if x.strip()}
    return EXTENSIONS_TEXTE | (demandees & EXTENSIONS_SUR_ACCORD)


def controler_diff(fichiers: dict[str, str], existants: dict[str, str] | None = None) -> dict:
    """Vérifie un lot de fichiers proposés (chemin → contenu). Retourne {ok, constats, lignes}."""
    existants = existants or {}
    constats: list[str] = []
    lignes = 0
    octets = 0
    permises = extensions_permises()
    # La taille d'abord : rien n'est analysé au-delà du plafond, pour qu'un lot démesuré ne coûte rien au serveur.
    total = sum(len(c.encode("utf-8", errors="replace")) for c in fichiers.values() if isinstance(c, str))
    if total > OCTETS_MAX:
        return {"ok": False, "constats": [f"{total} octets proposés : plafond {OCTETS_MAX}"], "lignes": 0}
    for chemin, contenu in fichiers.items():
        sur = _chemin_sur(chemin)
        if sur is None:
            constats.append(f"{chemin} : chemin refusé (absolu, remontant ou caché)")
            continue
        nom = PurePosixPath(sur).name
        if any(sur.startswith(i) or sur.endswith(i) or nom == i for i in INTERDITS_CHEMINS) or INTERDITS_MOTIF.search(sur):
            constats.append(f"{sur} : fichier d'infrastructure ou de service, hors périmètre du Bâtisseur")
        suffixe = PurePosixPath(sur).suffix.lower()
        if suffixe in EXTENSIONS_SUR_ACCORD and suffixe not in permises:
            constats.append(f"{sur} : type de fichier fermé par défaut (le fondateur l'ouvre avec SITE_EXTENSIONS_EN_PLUS={suffixe} dans .env)")
        elif suffixe not in permises:
            constats.append(f"{sur} : type de fichier non autorisé (texte seulement)")
        if not isinstance(contenu, str):
            constats.append(f"{sur} : contenu illisible")
            continue
        octets += len(contenu.encode("utf-8", errors="replace"))
        trouves = constats_balises(contenu)
        trouves += [libelle for motif, libelle in MOTIFS_SECRETS if libelle not in trouves and motif.search(contenu)]
        constats.extend(f"{sur} : {libelle}" for libelle in trouves)
        avant = (existants.get(sur) or "").splitlines()
        apres = contenu.splitlines()
        lignes += _lignes_changees(avant, apres)
    if lignes > LIGNES_MAX:
        constats.append(f"diff de {lignes} lignes : plafond {LIGNES_MAX} (découper en plusieurs propositions)")
    if octets > OCTETS_MAX:
        constats.append(f"{octets} octets proposés : plafond {OCTETS_MAX}")
    return {"ok": not constats, "constats": constats, "lignes": lignes}


def _lignes_changees(avant: list[str], apres: list[str]) -> int:
    import difflib

    if len(avant) > 2000 or len(apres) > 2000:
        # Gros fichier : compte des lignes ajoutées ou retirées, en temps proportionnel (la comparaison fine est quadratique).
        a, b = Counter(avant), Counter(apres)
        return max(sum((b - a).values()), sum((a - b).values()))
    n = 0
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, avant, apres, autojunk=False).get_opcodes():
        if op != "equal":
            n += max(i2 - i1, j2 - j1)
    return n


def paquets_requirements(texte: str) -> list[tuple[str, str]]:
    out = []
    for ligne in (texte or "").splitlines():
        ligne = ligne.split("#", 1)[0].strip()
        m = re.match(r"^([A-Za-z0-9_.-]+)(?:\[[^\]]*\])?==([A-Za-z0-9_.+-]+)$", ligne)
        if m:
            out.append((m.group(1).lower(), m.group(2)))
    return out


def paquets_package_lock(texte: str) -> list[tuple[str, str]]:
    import json

    try:
        d = json.loads(texte or "{}")
    except ValueError:
        return []
    out = []
    for chemin, info in (d.get("packages") or {}).items():
        if chemin.startswith("node_modules/") and isinstance(info, dict) and info.get("version"):
            out.append((chemin.rsplit("node_modules/", 1)[-1], str(info["version"])))
    return out[:400]


def audit_osv(paquets: list[tuple[str, str]], ecosysteme: str, *, client: httpx.Client | None = None) -> dict:
    """Interroge la base OSV pour chaque (paquet, version). Pas d'installation, pas d'exécution : une requête, une réponse."""
    if not paquets:
        return {"ok": True, "vulnerables": [], "verifies": 0, "erreur": None}
    propre = client is None
    client = client or httpx.Client(timeout=30)
    try:
        r = client.post(OSV, json={"queries": [{"package": {"name": n, "ecosystem": ecosysteme}, "version": v} for n, v in paquets]})
        if r.status_code != 200:
            return {"ok": False, "vulnerables": [], "verifies": 0, "erreur": f"OSV a répondu {r.status_code}"}
        resultats = r.json().get("results") or []
    except (httpx.HTTPError, ValueError) as exc:
        return {"ok": False, "vulnerables": [], "verifies": 0, "erreur": f"OSV injoignable : {str(exc)[:120]}"}
    finally:
        if propre:
            client.close()
    vulnerables = []
    for (nom, version), res in zip(paquets, resultats):
        ids = [v.get("id") for v in (res.get("vulns") or []) if v.get("id")]
        if ids:
            vulnerables.append({"paquet": nom, "version": version, "avis": ids[:5]})
    return {"ok": not vulnerables, "vulnerables": vulnerables, "verifies": len(paquets), "erreur": None}


def controler_en_tetes(en_tetes: dict) -> dict:
    """Après une mise en ligne : les en-têtes de sécurité attendus sont-ils là ? Manquants = avertissement, pas retour arrière."""
    bas = {k.lower(): v for k, v in (en_tetes or {}).items()}
    manquants = [h for h in EN_TETES_ATTENDUS if h not in bas]
    return {"ok": not manquants, "manquants": manquants}
