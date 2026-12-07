"""Sonde du domaine : DNS, certificat, réponse HTTP, en-têtes de sécurité. Des faits datés, pas d'avis. Utilisée par le
Bâtisseur à la demande, après chaque mise en ligne, et par le point hebdomadaire.

Le nom est résolu une fois ; le certificat et la page sont lus sur l'adresse contrôlée, pas sur une seconde résolution, et une
redirection passe par le même filtre que toute lecture d'agent (0.10, audit du 26/10, CC-05)."""
from __future__ import annotations

import socket
import ssl
from datetime import datetime, timezone

import httpx

from core import porte_securite

OCTETS_PAGE = 500_000          # la sonde lit des en-têtes et un statut : inutile de télécharger une page entière


def _resoudre(hote: str) -> list[str]:
    try:
        return sorted({x[4][0] for x in socket.getaddrinfo(hote, None, proto=socket.IPPROTO_TCP)})
    except OSError:
        return []


def _certificat(hote: str, delai: float = 8.0, adresse: str | None = None) -> dict:
    """Le certificat présenté pour `hote`. Avec `adresse`, la connexion part vers cette adresse déjà contrôlée ; le certificat
    reste vérifié pour le nom."""
    try:
        ctx = ssl.create_default_context()
        with socket.create_connection((adresse or hote, 443), timeout=delai) as s, ctx.wrap_socket(s, server_hostname=hote) as t:
            cert = t.getpeercert()
        fin = datetime.strptime(cert["notAfter"], "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
        jours = (fin - datetime.now(timezone.utc)).days
        emetteur = dict(x[0] for x in cert.get("issuer", ())).get("organizationName", "")
        return {"ok": jours > 7, "expire_le": fin.date().isoformat(), "jours": jours, "emetteur": emetteur}
    except (OSError, ssl.SSLError, KeyError, ValueError) as exc:
        return {"ok": False, "detail": str(exc)[:120]}


def sonder(domaine: str, *, client: httpx.Client | None = None, resoudre=_resoudre, certificat=None) -> dict:
    """Retourne un relevé daté. `resoudre` et `certificat` sont injectables pour les tests."""
    hote = (domaine or "").replace("https://", "").replace("http://", "").split("/")[0].strip()
    if not hote:
        return {"ok": False, "detail": "domaine absent"}
    releve: dict = {"domaine": hote, "releve_le": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    from core import reseau

    ips = resoudre(hote)
    adresses, motif = reseau.adresses_publiques(hote, resoudre=lambda h: ips) if ips else ([], "")
    if ips and not adresses:
        # un hôte interne (réseau Docker, boucle locale, métadonnées cloud) n'est jamais relevé : ni DNS, ni certificat, ni HTTP
        return {**releve, "ok": False, "detail": f"hors périmètre : {motif}", "constats": [f"domaine refusé : {motif}"]}
    releve["dns"] = {"ok": bool(ips), "adresses": ips}
    if not ips:
        releve["certificat"] = {"ok": False, "detail": "pas de DNS"}
    elif certificat is None:
        releve["certificat"] = _certificat(hote, adresse=adresses[0])
    else:
        releve["certificat"] = certificat(hote)
    propre = client is None
    client = client or httpx.Client(timeout=15)
    try:
        if ips:
            import time

            # Le domaine sondé garde les adresses déjà contrôlées ; un autre nom, atteint par redirection, est résolu puis filtré.
            connu = hote.lower().rstrip(".")
            debut = time.perf_counter()
            statut, _, erreur, recus = reseau.lire_complet(f"https://{hote}/", client=client, octets_max=OCTETS_PAGE, en_tetes={"User-Agent": "ZelijCore/sonde"},
                                                           resoudre=lambda h: ips if h == connu else resoudre(h))
            duree_ms = int((time.perf_counter() - debut) * 1000)
            if statut:
                en_tetes = porte_securite.controler_en_tetes(recus)
                releve["http"] = {"ok": statut == 200, "statut": statut, "duree_ms": duree_ms, "en_tetes_manquants": en_tetes["manquants"]}
            else:
                releve["http"] = {"ok": False, "detail": f"injoignable : {erreur[:160]}"}
        else:
            releve["http"] = {"ok": False, "detail": "pas de DNS"}
    finally:
        if propre:
            client.close()
    releve["ok"] = bool(releve["dns"]["ok"] and releve["certificat"].get("ok") and releve["http"].get("ok"))
    constats = []
    if not releve["dns"]["ok"]:
        constats.append("DNS : aucune adresse")
    if not releve["certificat"].get("ok"):
        constats.append("certificat : " + (f"expire dans {releve['certificat']['jours']} jour(s)" if "jours" in releve["certificat"] else releve["certificat"].get("detail", "invalide")))
    if not releve["http"].get("ok"):
        constats.append("HTTP : " + str(releve["http"].get("statut") or releve["http"].get("detail")))
    if releve["http"].get("en_tetes_manquants"):
        constats.append("en-têtes de sécurité manquants : " + ", ".join(releve["http"]["en_tetes_manquants"]))
    releve["constats"] = constats
    return releve
