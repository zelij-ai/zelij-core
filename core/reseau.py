"""Réseau sortant des agents : une adresse lue par un agent doit être publique. Les adresses privées, de boucle locale, de
lien local et les noms internes (métadonnées cloud, services du réseau Docker) sont refusés avant toute connexion, à chaque
saut de redirection, et la réponse est plafonnée. Une page lue par un agent peut contenir des consignes hostiles : ce filtre
empêche qu'elles servent à sonder l'intérieur du serveur.

Adresse épinglée (0.10, audit du 26/10, CC-05) : le nom est résolu UNE fois, les adresses obtenues sont contrôlées, et la
connexion part vers l'une de ces adresses-là, pas vers le nom. Sans cela, un nom qui répond « publique » au contrôle puis
« 127.0.0.1 » à la connexion (re-liaison DNS) faisait entrer l'agent à l'intérieur. Le certificat reste vérifié pour le nom
demandé : la connexion annonce ce nom au serveur (SNI) et c'est lui que le certificat doit porter."""
from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urljoin, urlsplit

import httpx

NOMS_INTERDITS = ("localhost", "metadata.google.internal", "metadata", "kubernetes.default")
SUFFIXES_INTERDITS = (".localhost", ".internal", ".local", ".lan", ".home", ".corp", ".intranet")
OCTETS_MAX = 2_000_000
SAUTS_MAX = 5
ADRESSES_ESSAYEES = 3          # une adresse injoignable ne condamne pas la lecture : on essaie les suivantes, toutes contrôlées


def _candidates(ips: list[str]) -> list[str]:
    """Les adresses à essayer, dans l'ordre. Quand le nom a des adresses IPv4 et IPv6, une IPv6 reste dans la liste : une machine
    qui ne sort qu'en IPv6 doit pouvoir lire un site qui a beaucoup d'adresses IPv4."""
    v4, v6 = [ip for ip in ips if ":" not in ip], [ip for ip in ips if ":" in ip]
    if v4 and v6:
        return v4[:ADRESSES_ESSAYEES - 1] + v6[:1]
    return ips[:ADRESSES_ESSAYEES]


def _resoudre(hote: str) -> list[str]:
    return sorted({x[4][0] for x in socket.getaddrinfo(hote, None, proto=socket.IPPROTO_TCP)})


def adresses_publiques(hote: str, *, resoudre=_resoudre) -> tuple[list[str], str]:
    """(adresses, motif). Les adresses du nom, IPv4 d'abord, si TOUTES sont publiques ; sinon aucune, avec le motif du refus.
    Un nom sans point (service d'un réseau interne) est refusé. Un hôte donné en adresse rend cette adresse, sans résolution."""
    h = (hote or "").strip().lower().rstrip(".")
    if not h:
        return [], "hôte absent"
    if h in NOMS_INTERDITS or h.endswith(SUFFIXES_INTERDITS):
        return [], f"nom interne refusé ({h})"
    try:
        ips = [ipaddress.ip_address(h.strip("[]"))]
    except ValueError:
        if "." not in h:
            return [], f"nom sans domaine refusé ({h})"
        try:
            ips = [ipaddress.ip_address(x) for x in resoudre(h)]
        except (OSError, ValueError) as exc:
            return [], f"résolution impossible ({str(exc)[:80]})"
        if not ips:
            return [], "aucune adresse"
    for ip in ips:
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved or ip.is_unspecified or not ip.is_global:
            return [], f"adresse non publique refusée ({ip})"
    return [str(ip) for ip in sorted(ips, key=lambda ip: (ip.version, int(ip)))], ""


def adresse_publique(hote: str, *, resoudre=_resoudre) -> tuple[bool, str]:
    """(ok, motif). Un nom sans point (service d'un réseau interne) ou dont une adresse résolue n'est pas publique est refusé."""
    ips, motif = adresses_publiques(hote, resoudre=resoudre)
    return bool(ips), motif


def est_une_adresse(hote: str) -> bool:
    try:
        ipaddress.ip_address((hote or "").strip("[]"))
        return True
    except ValueError:
        return False


def epingler(url: str, ip: str) -> tuple[str, dict, dict]:
    """(adresse de connexion, en-têtes, extensions) pour joindre `url` par l'adresse `ip` déjà contrôlée. La connexion part
    vers l'adresse ; l'en-tête Host et le nom annoncé au serveur (SNI) restent ceux du nom demandé, donc le certificat est
    vérifié pour ce nom. Un hôte déjà donné en adresse ne change pas.
    « Connection: close » : une connexion ouverte pour un nom ne sert jamais à un autre nom hébergé à la même adresse, donc le
    certificat est vérifié pour chaque nom lu. Lève ValueError si l'adresse est illisible (port non numérique, nom invalide)."""
    parts = urlsplit(url)
    hote = parts.hostname or ""
    if est_une_adresse(hote):
        return url, {}, {}
    try:
        hote = httpx.URL(url).raw_host.decode("ascii")       # un nom accentué part sous sa forme ASCII (IDNA), comme le ferait httpx
    except (httpx.InvalidURL, UnicodeError) as exc:
        raise ValueError(str(exc)) from exc
    port = f":{parts.port}" if parts.port else ""
    litteral = f"[{ip}]" if ":" in ip else ip
    chemin = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
    return f"{parts.scheme}://{litteral}{port}{chemin}", {"Host": hote + port, "Connection": "close"}, {"sni_hostname": hote}


def lire_complet(url: str, *, client: httpx.Client | None = None, resoudre=_resoudre, octets_max: int = OCTETS_MAX, en_tetes: dict | None = None,
                 sortie_permise=None) -> tuple[int, str, str, dict]:
    """GET en https seulement, redirections suivies une par une avec le filtre à chaque saut, connexion épinglée sur une adresse
    contrôlée, corps plafonné. (statut, texte, erreur, en-têtes de la réponse).
    `sortie_permise(url) -> bool`, s'il est donné, est demandé à chaque saut : la règle de sortie de l'exécuteur (après une lecture
    privée, seul le site de l'entreprise) vaut aussi pour les redirections (audit du 26/10, CC-07)."""
    propre = client is None
    client = client or httpx.Client(timeout=20)
    try:
        for _ in range(SAUTS_MAX + 1):
            parts = urlsplit(url)
            if parts.scheme != "https":
                return 0, "", "seules les adresses https sont lues", {}
            if sortie_permise is not None and not sortie_permise(url):
                return 0, "", "adresse refusée : redirection vers un domaine non permis après une lecture privée", {}
            ips, motif = adresses_publiques(parts.hostname or "", resoudre=resoudre)
            if not ips:
                return 0, "", f"adresse refusée : {motif}", {}
            suivante, derniere = None, None
            for ip in _candidates(ips):
                try:
                    cible, hote, extensions = epingler(url, ip)
                except ValueError:
                    return 0, "", "adresse illisible", {}
                try:
                    with client.stream("GET", cible, headers={**(en_tetes or {}), **hote}, extensions=extensions, follow_redirects=False) as r:
                        if r.is_redirect and r.headers.get("location"):
                            suivante = urljoin(url, r.headers["location"])      # relative au nom demandé, pas à l'adresse épinglée
                            break
                        morceaux, total = [], 0
                        for bloc in r.iter_bytes():
                            total += len(bloc)
                            if total > octets_max:
                                return r.status_code, b"".join(morceaux).decode(r.encoding or "utf-8", errors="replace"), "réponse tronquée au plafond", dict(r.headers)
                            morceaux.append(bloc)
                        return r.status_code, b"".join(morceaux).decode(r.encoding or "utf-8", errors="replace"), "", dict(r.headers)
                except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
                    derniere = exc                                               # adresse injoignable : la suivante, déjà contrôlée
                except httpx.HTTPError as exc:
                    return 0, "", f"erreur de lecture : {str(exc)[:200]}", {}
            if suivante is None:
                return 0, "", f"erreur de lecture : {str(derniere)[:200]}", {}
            url = suivante
        return 0, "", "trop de redirections", {}
    finally:
        if propre:
            client.close()


def robots_permet(url: str, *, agent: str = "ZelijCore", client: httpx.Client | None = None, resoudre=_resoudre) -> bool:
    """Le robots.txt du site permet-il cette lecture ? Absent (4xx) : permis. Injoignable ou en erreur : refusé, par prudence."""
    from urllib.robotparser import RobotFileParser

    p = urlsplit(url)
    statut, texte, _ = lire(f"https://{p.netloc}/robots.txt", client=client, resoudre=resoudre, octets_max=500_000, en_tetes={"User-Agent": agent})
    if 400 <= statut < 500:
        return True
    if statut != 200:
        return False
    regles = RobotFileParser()
    regles.parse(texte.splitlines())
    return regles.can_fetch(agent, url)


def lire(url: str, *, client: httpx.Client | None = None, resoudre=_resoudre, octets_max: int = OCTETS_MAX, en_tetes: dict | None = None,
         sortie_permise=None) -> tuple[int, str, str]:
    """Comme `lire_complet`, sans les en-têtes : (statut, texte, erreur)."""
    return lire_complet(url, client=client, resoudre=resoudre, octets_max=octets_max, en_tetes=en_tetes, sortie_permise=sortie_permise)[:3]
