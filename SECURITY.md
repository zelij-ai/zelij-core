# Sécurité

## Signaler une faille

Écrivez à **securite@zelij.ai** avec ce que vous avez vu, comment le reproduire et, si vous l'avez, un correctif. N'ouvrez pas d'issue publique avant que la correction soit publiée : une faille décrite en public avant son correctif met en danger toutes les installations.

Nous répondons à chaque signalement, dans l'ordre d'arrivée, puis l'échange se poursuit jusqu'à la correction. Les correctifs de sécurité sortent dans une version dédiée, signalée dans `CHANGELOG.md`, avec votre nom si vous le souhaitez, et chaque constat corrigé reçoit un avis de sécurité GitHub avec les versions touchées. Divulgation coordonnée : nous proposons 30 jours après la publication du correctif pour ce qu'il couvre, 90 jours au plus pour l'ensemble d'un rapport.

Pas de programme de récompense : un merci public et une mention dans le journal des versions.

## Versions suivies

Seule la dernière version publiée reçoit des correctifs. Mettez à jour avec `git pull` puis `docker compose up -d --build` (voir `docs/INSTALLATION.md`).

## Ce que le noyau garantit

Chaque point ci-dessous est testé (`tests/test_securite.py` et les fichiers `tests/test_audit_*.py`) ; un changement qui le casse ne passe pas la CI.

- **Modules** : rien ne s'installe ni ne s'exécute sans la signature Ed25519 de l'éditeur, et la signature couvre l'empreinte SHA-256 de chaque fichier du module.
- **Connexion** : liens à usage unique de vingt minutes, hachés en base ; freins par adresse, par IP et global ; en production, aucun lien n'est créé ni journalisé si l'envoi d'e-mails n'est pas configuré.
- **Formulaires** : cookie de session HMAC `HttpOnly` `SameSite=Strict`, contrôle d'origine et jeton anti-CSRF sur chaque POST.
- **Pages** : politique de sécurité du contenu stricte, aucun script en ligne, `nosniff`, `X-Frame-Options`, `Referrer-Policy`, HSTS en https.
- **Agents** : ce qu'un agent lit arrive encadré comme contenu externe, jamais comme consigne ; il ne lit que des adresses https publiques (adresses privées, de boucle locale, de lien local et noms internes refusés à chaque saut), et la connexion part vers l'adresse qui vient d'être contrôlée, pas vers une seconde résolution du nom, le certificat restant vérifié pour ce nom ; après une lecture privée (dépôt, finances, contacts), il ne contacte plus que le site de l'entreprise, redirections comprises ; il ne lit jamais un fichier sensible du dépôt (`.env`, clés, certificats, secrets).
- **Porte de sécurité** : un filtre d'hygiène sur ce qu'un agent propose au dépôt, pas une garantie. Elle relève les secrets, fichiers d'infrastructure, scripts en ligne, cadres, appels réseau tiers, scripts de CDN sans version exacte ou sans empreinte `integrity`, et refuse les chemins hors du dépôt. Elle n'accepte par défaut que le contenu d'un site (HTML, CSS, JavaScript, JSON, Markdown, texte, XML, SVG, CSV) ; du code Python ou un fichier de configuration TOML ou YAML ne passe que si le fondateur a ouvert cette extension avec `SITE_EXTENSIONS_EN_PLUS`. Elle travaille sur des formes connues : une proposition qui la passe reste à relire, c'est pourquoi la mise en ligne exige une décision du fondateur. Décision documentée : Google Fonts est admis sans empreinte, sa feuille de style étant générée par navigateur.
- **Décisions** : une décision irréversible ou au-dessus du seuil ne s'approuve qu'au bureau, après la case « j'ai lu le paquet » vérifiée par le serveur ; les liens signés et Telegram ne peuvent que la refuser.
- **Conteneur** : utilisateur sans privilège, système de fichiers en lecture seule, aucune capacité, pas d'élévation, limites de processus et de mémoire.
- **Dépendances** : ce qui entre dans l'image est désigné par une empreinte, pas par une étiquette. Toutes les dépendances Python, directes et tirées par d'autres, sont à version exacte dans `requirements-verrou.txt` et installées avec `pip install --require-hashes` : un fichier qui ne correspond à aucune empreinte n'entre pas. Les images de base (Python, PostgreSQL, Caddy) sont figées par digest et les actions de CI par SHA de commit ; Dependabot propose leurs mises à jour. `tests/test_chaine_approvisionnement.py` le vérifie à chaque demande de fusion.
- **Réseau sortant** : rien ne part vers zelij.ai ; chaque destination possible et le réglage qui la coupe sont listés dans `docs/INSTALLATION.md`, section « Ce qui sort sur le réseau ».
- **Exports** : les cellules des CSV qui ressemblent à une formule de tableur sont neutralisées.

## Ce que le noyau ne protège pas

La clé Claude du fondateur, le `.env`, la clé SSH de déploiement et la base vivent sur la machine du fondateur : leur protection dépend de cette machine (mises à jour, pare-feu, accès). Le guide d'installation dit comment les tenir hors du dépôt et hors des journaux.

## Vérifications avant chaque version

`python -m pytest -q`, `pyflakes core scripts tests`, `pip-audit` sur `requirements.txt` et sur le verrou (aucun avis), `bandit -r core scripts -ll` (aucun constat moyen ou haut), `python scripts/controle_publication.py` (rien d'interne). La CI les exécute sur chaque demande de fusion.
