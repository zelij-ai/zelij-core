# Zelij Core

<details><summary>🌐 <b>Français</b></summary><p><a href="README.md">English</a> · <a href="README.zh-CN.md">简体中文</a> · <a href="README.zh-TW.md">繁體中文</a> · <a href="README.ja.md">日本語</a> · <a href="README.ko.md">한국어</a> · <a href="README.tr.md">Türkçe</a> · <a href="README.ru.md">Русский</a> · <a href="README.vi.md">Tiếng Việt</a> · <a href="README.th.md">ไทย</a> · <a href="README.de.md">Deutsch</a> · <a href="README.es.md">Español</a> · <a href="README.uk.md">Українська</a> · <a href="README.pl.md">Polski</a> · <a href="README.pt-BR.md">Português (Brasil)</a> · <a href="README.ar.md">العربية</a> · <a href="README.fa.md">فارسی</a> · <a href="README.id.md">Bahasa Indonesia</a> · <a href="README.it.md">Italiano</a> · <a href="README.el.md">Ελληνικά</a> · <a href="README.ml.md">മലയാളം</a> · <a href="README.ur.md">Roman Urdu</a> · <a href="README.ro.md">Română</a></p></details>

**Montez votre startup 100 % native IA.** Un bureau où quatre agents travaillent pour vous : ils proposent, vous décidez. Votre machine, votre clé Claude, vos données ; rien ne téléphone à personne.

**[Essayer la démonstration en ligne](https://demo.zelij.ai)** · **[Installer en une ligne](#installer-en-une-ligne)** · **[Fork = votre entreprise](#fork--votre-entreprise)**

![L'aquarium de Zelij Core : le fondateur et quatre agents échangent, proposent des décisions et exécutent ce qui est approuvé](docs/img/aquarium.gif)

*L'aquarium, sur une journée simulée. Dans votre installation, chaque carte est une action réelle de vos agents, en direct et rejouable sur vingt-quatre heures. L'or, c'est vous : rien de ce qui engage ne se fait avant votre décision. Les visages sont ceux de personnages fictifs.*

[![ci](https://github.com/zelij-ai/zelij-core/actions/workflows/ci.yml/badge.svg)](https://github.com/zelij-ai/zelij-core/actions/workflows/ci.yml) [![version](https://img.shields.io/github/v/release/zelij-ai/zelij-core?label=version)](https://github.com/zelij-ai/zelij-core/releases) [![licence](https://img.shields.io/badge/licence-AGPL--3.0-1c1917)](LICENSE)

## Fork = votre entreprise

Zelij Core est fait pour être forké : votre fork est votre entreprise.

1. **Forkez** ce dépôt, en privé si vous voulez garder vos consignes pour vous.
2. **Choisissez votre équipe de départ** dans `.env` : `EQUIPE=media`, `EQUIPE=boutique` ou `EQUIPE=cabinet`. Les quatre agents
   apprennent votre métier ; leurs outils et les règles de la maison ne changent pas.
3. **Écrivez la vôtre** si votre métier n'y est pas : un dossier `equipes/<votre-nom>/`, quelques règles par agent. Voir
   [equipes/README.md](equipes/README.md).
4. **Gardez le noyau à jour** : vos fichiers vivent à côté de lui, les mises à jour arrivent sans conflit.

Une équipe qui marche pour votre métier peut servir à d'autres : proposez-la par une demande de fusion.

## Essayer en une minute, sans clé

Rien à installer : **[demo.zelij.ai](https://demo.zelij.ai)** vous donne votre propre bac à sable, une entreprise fictive que personne d'autre ne voit et qui s'efface au bout d'une heure. Sur votre machine, une commande :

```bash
docker run --rm -p 127.0.0.1:8000:8000 -e CORE_DEMO=1 ghcr.io/zelij-ai/zelij-core
```

Ouvrez `http://localhost:8000` et entrez dans la démonstration : une entreprise fictive, quatre agents simulés, des décisions à approuver, l'aquarium qui rejoue leur journée. Aucune clé, aucun compte, aucun coût ; rien n'est envoyé à un modèle et tout disparaît à l'arrêt. Quand vous êtes convaincu, passez à l'installation réelle ci-dessous. Depuis les sources, c'est `git clone https://github.com/zelij-ai/zelij-core.git && cd zelij-core && docker compose -f docker-compose.demo.yml up --build`.

Si la démonstration vous a convaincu, une étoile sur ce dépôt aide d'autres fondateurs à le trouver.

## Installer en une ligne

Sur une machine qui a Docker :

```bash
curl -fsSL https://raw.githubusercontent.com/zelij-ai/zelij-core/main/scripts/installer.sh | sh
```

Le script récupère cette version dans `./zelij-core`, écrit `.env` avec un mot de passe de base et une clé de session tirés au hasard sur votre machine, et démarre le bureau sur `http://localhost:8000`, joignable depuis cette machine seulement. Il n'installe rien sur le système, ne demande jamais sudo et ne lit aucune clé : vous posez votre clé Claude dans `.env` ensuite. Relancé au même endroit, il met à jour ; `.env`, vos données et vos portraits ne sont pas touchés. Il fait moins de 200 lignes et se lit avant de se lancer :

```bash
curl -fsSLO https://raw.githubusercontent.com/zelij-ai/zelij-core/main/scripts/installer.sh && less installer.sh && sh installer.sh
```

`sh installer.sh --demo` lance la démonstration seule. Mise en ligne en https, SMTP et sauvegardes : [Installation](docs/INSTALLATION.md).

## Démarrer

À la main, pas à pas :

```bash
git clone https://github.com/zelij-ai/zelij-core.git && cd zelij-core
cp .env.example .env     # clé Claude, plafond, SECRET_KEY, mot de passe de base
docker compose up -d --build
```

Le bureau répond sur `http://localhost:8000`. Il tourne par défaut en production : il lui faut `FONDATEUR_EMAIL` et un serveur SMTP pour envoyer le lien de connexion. Pour un essai sur votre propre machine, ajoutez `CORE_ENV=local` à `.env` : le lien de connexion est alors écrit dans les journaux du conteneur (`docker compose logs core-app`).

Guides complets : **[Installation](docs/INSTALLATION.md)** (machine vide → bureau en https, SMTP, Software factory, sauvegardes, dépannage), **[Mode d'emploi](docs/MODE-D-EMPLOI.md)** (chaque page, les agents, les décisions, le coût), [Première semaine](docs/premiere-semaine.md). Vos photos (fondateur, agents) se déposent dans [`portraits/`](portraits/README.md).

Depuis l'image publiée, sans construction locale (`CORE_IMAGE_TAG=v…` dans `.env` pour fixer la version) :

```bash
docker compose -f docker-compose.yml -f docker-compose.image.yml up -d
```

En local sans Docker :

```bash
pip install -r requirements-dev.txt
uvicorn core.bureau.app:app --reload
```

## Ce que fait le noyau

- **Le bureau** : une page. Les décisions qui attendent, une demande au Chef de cabinet, les dernières exécutions avec leur coût, le journal, les agents, les modules installés.
- **Le paquet de décision** : objectif, proposition, pourquoi maintenant, options, recommandation, risques, réversibilité, plan, retour arrière, impact. Un paquet incomplet ne s'ouvre pas. Approuver, refuser, ou demander des changements avec une consigne obligatoire transmise à l'agent.
- **Les règles de la maison** : rien de ce qui engage (argent, exposition publique, suppression, irréversible) ne se fait sans décision ; un fait est daté et sourcé ou marqué « non vérifié » ; le journal ne s'efface pas.
- **La passerelle** : la clé Claude du fondateur, le coût de chaque appel calculé depuis l'usage et les tarifs publics datés, un plafond mensuel qui bloque.
- **L'exécuteur** : une boucle d'appel bornée (budget de tours par agent), des outils sobres, un refus du modèle traité comme un résultat.
- **Les modules** : la seule façon d'étendre le noyau. Interface stable, manifeste `pack.json` signé Ed25519 par l'éditeur, empreinte de chaque fichier couverte par la signature, vérification avant installation. Les cibles de déploiement et les agents supplémentaires passent par là.
- **Finances** : ventes confirmées (import Stripe en lecture ou saisie avec preuve), charges déclarées qui reviennent chaque mois, coût des agents mesuré, journal du mois, export CSV pour l'expert-comptable. Rien n'est déclaré ni facturé.
- **Contacts** : une fiche par personne, base légale obligatoire, durée de conservation, échanges, droits exercés ; un contact opposé ne reçoit plus rien, un contact échu est oublié et seul le journal des droits reste.
- **Publication** : une page rédigée par l'agent marketing devient un brouillon, puis une décision ; approuvée, elle est proposée au site comme demande de fusion GitHub ou brouillon WordPress. Le dernier geste, fusionner ou publier, est le vôtre : sur GitHub, ou depuis le bureau.
- **Dans la poche** : chaque décision arrive sur votre téléphone, par e-mail avec deux liens signés à usage unique, ou par Telegram avec trois boutons. Vous approuvez depuis la file du métro ; l'aquarium bouge dès que vous répondez. Même porte, même journal que depuis le bureau.
- **Aquarium** : regardez vos agents travailler, chaque bulle est une action réelle des dernières 24 heures ; les anneaux en pointillé sont des postes libres. Une page publique partageable, badge « by zelij.ai ».
- **Catalogue** : ce que l'édition libre ne contient pas, nommé honnêtement ; un module acheté chez l'éditeur s'installe ici, signé et vérifié. Aucun paiement ne passe par le bureau.
- **Software factory** : le Bâtisseur lit et propose sur un seul dépôt, par demandes de fusion passées par la porte de sécurité (300 lignes, texte seulement, aucun secret, aucun fichier d'infrastructure, dépendances sans vulnérabilité connue via OSV) ; mise en ligne sur un serveur Linux en SSH ou chez OVH (domaine et DNS par l'API) avec bascule atomique, test de fumée et retour arrière ; sonde du domaine ; sauvegarde quotidienne du bureau. Il ne fusionne jamais, ne paie jamais, ne touche jamais au bureau.
- **Les agents** : un dossier par agent, un `agent.md` avec un en-tête simple et des consignes en français. Quatre agents : Camille Aubert (chef-de-cabinet), Élise Tanguy (croissance, marketing et produits), Nour Bellamy (finances-clients), Sacha Ferrand (batisseur, software factory). Le fondateur s'adresse à chacun depuis le bureau ; un paquet approuvé qui désigne un agent et une tâche s'exécute aussitôt, dans les limites du plan.

## Clé publique de l'éditeur

Les modules du catalogue sont signés par zelij.ai. La clé publique à poser dans `ZELIJ_CLE_PUBLIQUE` (déjà renseignée dans `.env.example`) :

```
8da6c92455558c15a1566b333cef22fb5fc60aad9ffbf811f372e4bb7eacc42a
```

## Sécurité

Ce que le noyau garantit, et qui est testé (`tests/test_securite.py`) :

- **Modules** : un module ne s'installe et ne s'exécute que signé par l'éditeur (Ed25519), et la signature couvre l'empreinte SHA-256 de chaque fichier de code : un fichier modifié, ajouté ou retiré après la signature met le module hors jeu.
- **Connexion** : liens à usage unique de 20 minutes, hachés en base ; freins par adresse, par IP et global sur les demandes de lien, pour que le bureau ne serve jamais de relais de courriels ; sans SMTP configuré en production, aucun lien n'est créé ni journalisé.
- **Formulaires** : cookie de session HMAC `HttpOnly` `SameSite=Strict`, contrôle d'origine et jeton anti-CSRF par session sur chaque POST.
- **Pages** : politique de sécurité du contenu stricte (`default-src 'self'`, aucun script en ligne, aucun cadre), `nosniff`, `X-Frame-Options`, `Referrer-Policy`, HSTS quand l'origine est en https.
- **Agents** : ce qu'un agent lit (page web, fichier du dépôt) lui arrive encadré comme contenu externe, jamais comme consigne ; un agent n'exécute que les outils de sa fiche et, dès qu'il a lu une donnée privée, ne peut plus appeler que le site de l'entreprise ; il ne lit que des adresses https publiques (adresses privées, de boucle locale, de lien local et noms internes refusés à chaque saut de redirection, réponse plafonnée) ; la porte de sécurité bloque secrets, fichiers d'infrastructure, scripts, cadres et appels réseau vers des domaines tiers.
- **Conteneur** : utilisateur sans privilège, système de fichiers en lecture seule, aucune capacité, pas d'élévation ; la clé du serveur SSH peut être imposée (`SSH_CLE_HOTE`).
- **Export comptable** : les cellules qui ressemblent à une formule de tableur sont neutralisées.

Signaler une faille : `securite@zelij.ai`, sans la publier avant correction. Avant chaque version, `pip-audit -r requirements.txt` et `bandit -r core scripts -ll` doivent être vides.

## Contribuer et suivre les versions

`CONTRIBUTING.md` dit comment une contribution arrive dans une version (et la règle : une cible de déploiement contribuée vaut le pack correspondant gratuit à vie). `SECURITY.md` dit comment signaler une faille. `CHANGELOG.md` dit ce que chaque version change et ce qu'il reste à faire au fondateur.

## Tests et contrôle de publication

```bash
python -m pytest -q
python scripts/controle_publication.py
```

Le contrôle de publication refuse clés, adresses IP, codes internes, adresses personnelles, mots de passe en clair, et les termes d'une liste privée (`ZELIJ_CORE_INTERDITS`) qui ne fait jamais partie du dépôt.

## Licence

GNU AGPL v3. Copyright (C) 2026 zelij.ai. Vous pouvez utiliser, modifier et redistribuer le noyau, à condition de publier vos modifications sous la même licence. L'édition complète qui fait tourner zelij.ai reste celle de l'éditeur.

by zelij.ai — https://zelij.ai/
