# Zelij Core : le bureau et les agents, un seul conteneur ; le schéma se crée au démarrage.
# Le processus tourne sans privilège (utilisateur `core`), le système de fichiers de l'image est en lecture seule (voir compose).
FROM python:3.13-slim@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7
WORKDIR /srv/app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/home/core
# Le paquet du registre GitHub se relie au dépôt public par cette étiquette (page du paquet, README, licence).
LABEL org.opencontainers.image.source="https://github.com/zelij-ai/zelij-core" \
      org.opencontainers.image.description="Zelij Core : le bureau et les agents d'une petite entreprise, un seul conteneur. -e CORE_DEMO=1 : la démonstration, sans clé." \
      org.opencontainers.image.licenses="AGPL-3.0-only"
RUN apt-get update && apt-get install -y --no-install-recommends openssh-client postgresql-client ca-certificates && rm -rf /var/lib/apt/lists/* \
    && groupadd -r -g 10001 core && useradd -r -u 10001 -g core -d /home/core -s /usr/sbin/nologin core \
    && mkdir -p /home/core /data/sauvegardes /srv/app/modules && chown -R core:core /home/core /data /srv/app
COPY requirements-verrou.txt .
# Incident eMudhra / emSign (python.org, 20/10/2026) : pip 26.2.2 depuis la roue vérifiée par empreinte, avant toute
# autre installation (un pip antérieur fait confiance aux intermédiaires compromis) ; certifi ≥ 2026.10.19 dans requirements.
RUN printf 'pip @ https://files.pythonhosted.org/packages/3f/06/3e4420302363fbb71be3c7f35ce042f54bfca330e3e66b3a2e3c4cca579f/pip-26.2.2-py3-none-any.whl --hash=sha256:fd7f4dfa8190e014013b9f08f3e973f4e4c26ffd179a204895533a7254813a70\n' > /tmp/pip-sure.txt \
    && python -m pip install --no-cache-dir --require-hashes -r /tmp/pip-sure.txt && rm /tmp/pip-sure.txt
# Toutes les dépendances, directes et tirées par d'autres, à version exacte et vérifiées par empreinte (0.10, audit du 26/10) :
# un fichier qui ne correspond à aucune empreinte du verrou n'entre pas dans l'image. Voir scripts/verrouiller.sh.
RUN pip install --no-cache-dir --require-hashes -r requirements-verrou.txt
COPY --chown=core:core core ./core
COPY --chown=core:core agents ./agents
COPY --chown=core:core equipes ./equipes
COPY --chown=core:core portraits ./portraits
COPY --chown=core:core infra/entree.sh ./entree.sh
USER core
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --retries=5 CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=4)"
# Production par défaut, démonstration avec CORE_DEMO=1 seul : voir infra/entree.sh. Les en-têtes X-Forwarded-* ne sont crus que
# s'ils viennent d'une adresse de FORWARDED_ALLOW_IPS (lue par uvicorn ; par défaut la boucle locale seulement) :
# docker-compose.tls.yml y met le réseau du serveur Caddy, personne d'autre ne peut se dire « l'adresse du visiteur ».
CMD ["sh", "/srv/app/entree.sh"]
