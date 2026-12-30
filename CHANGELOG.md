# Journal des versions

Chaque version dit ce qui change pour le fondateur et ce qu'il doit faire, s'il y a quelque chose à faire. Les correctifs de sécurité sont marqués **sécurité**.

## 0.11.1 — 2026-12-30

- **Une photo d'en-tête par page.** Avec `{{bandeau}}` dans le gabarit de votre site et vos photos dans
  `_gabarit/bandeaux.html`, chaque nouvelle page prend la suivante, avec son crédit et sa licence. À faire seulement si vous le
  voulez, et dans cet ordre : la mise à jour d'abord, `{{bandeau}}` dans le gabarit ensuite. L'emplacement du fichier se change
  avec `SITE_GABARIT_BANDEAUX` : voir `.env.example`. Un gabarit sans `{{bandeau}}` donne les mêmes pages qu'avant.
- **Si vous venez de la 0.10.1.** Aucun réglage à ajouter ni à modifier dans `.env`. Une table, `taches_modules`, se crée au
  premier démarrage ; vos données ne changent pas. Sauvegardez la base avant, comme pour toute mise à jour.

## 0.11.0 — 2026-12-28

- **Des agents en plus, par module.** Un module signé peut désormais apporter un agent : sa fiche, ses outils, une page dans le
  bureau et des relevés à heure fixe. Rien ne se charge sans trois conditions : vous l'avez installé, la signature de l'éditeur
  est valide, et chaque fichier est celui qui a été signé. Un module en défaut est écarté et nommé dans les journaux ; le bureau
  continue. Quatre modules sont écrits chez l'éditeur, leur vente n'est pas encore ouverte : Surveillance, Veille des prix, SEO
  et GEO, Prospection. Rien à faire après la mise à jour : sans module installé, vos agents restent les mêmes.

## 0.10.1 — 2026-12-27

- **Le bureau s'affiche de nouveau quand une décision exige d'être lue.** Avec une décision irréversible ou au-dessus du seuil
  de lecture en attente, la page `/bureau` répondait par une erreur 500 : le seuil manquait à l'affichage. Rien à faire
  après la mise à jour.
- **Gemini par l'interface compatible OpenAI.** Un agent s'arrêtait au deuxième tour d'un appel d'outil : Gemini joint à
  chaque appel un champ `extra_content` qu'il exige de retrouver au tour suivant, et la passerelle le perdait. Elle le rend
  maintenant tel quel. Rien ne change pour les autres fournisseurs. Rien à faire.
- **Publier une page sans sortir du bureau.** Trois manques relevés en usage réel sont comblés. La page Publications a un
  bouton « Fusionner » : le bureau fusionne la demande qu'il a ouverte pour la page, et refuse si son contenu a changé depuis
  ou si elle touche autre chose. Avec `PUBLICATION_FUSION=1`, votre approbation vaut fusion, et le paquet l'annonce. Avec
  `SITE_INDEX` et le repère `<!-- zelij:entrees -->`, la page d'index du site reçoit l'entrée de la nouvelle page dans la même
  demande. Une mise en ligne demandée en une phrase ouvre désormais la bonne décision, au lieu d'une décision approuvable mais
  sans effet. À faire seulement si vous voulez ces réglages : voir `.env.example`. Le jeton GitHub doit pouvoir écrire dans
  le dépôt du site pour fusionner.
- **Cloudflare Workers AI.** Il se branche par le réglage « openai » ; `docs/INSTALLATION.md` donne l'adresse, les noms de
  modèle et les limites relevées. La passerelle rend aussi au tour suivant la réflexion (`reasoning_content`) que certains
  fournisseurs joignent à leur réponse et exigent de retrouver. Rien à faire si vous restez sur Claude.
- **Installer sur AWS.** `docs/AWS.md` conduit l'installation sur une instance EC2 Amazon Linux 2023 : ports à ouvrir, adresse
  IP élastique, https, liens de connexion par Amazon SES, arrêt automatique facultatif. `scripts/preparer-ec2.sh` prépare
  l'instance avant le script d'installation : Docker, le plugin Compose (version fixée, refusée si son empreinte ne correspond
  pas), le groupe `docker` et un fichier d'échange de 1 Go pour les instances à 1 Go de mémoire. Il ne touche pas à votre
  compte AWS. Rien à faire sur une installation existante.

## 0.10.0 — 2026-12-07

- **sécurité, CC-05.** Quand un agent lit une page, la connexion part vers l'adresse qui vient d'être contrôlée, pas vers une
  seconde résolution du nom : un nom qui répond « adresse publique » au contrôle puis « adresse interne » à la connexion ne
  fait plus entrer l'agent sur le réseau du serveur. Le certificat reste vérifié pour le nom demandé. La sonde du domaine suit
  la même règle, redirections comprises. Rien à faire.
- **sécurité, CC-04.** La porte de sécurité n'accepte par défaut que le contenu d'un site (HTML, CSS, JavaScript, JSON,
  Markdown, texte, XML, SVG, CSV). Les fichiers `.py`, `.toml`, `.yml` et `.yaml`, qu'elle ne sait pas analyser, sont fermés.
  **À faire seulement si votre Bâtisseur doit en proposer** : `SITE_EXTENSIONS_EN_PLUS=.py,.toml` dans `.env`, extension par
  extension. Sans ce réglage, une telle proposition est refusée avec un message qui le dit.
- **sécurité, CC-18.** Toutes les dépendances Python de l'image, directes et tirées par d'autres, sont à version exacte dans
  `requirements-verrou.txt` et installées avec `pip install --require-hashes` : un fichier qui ne correspond à aucune empreinte
  n'entre pas dans l'image. Les images de base (Python, PostgreSQL, Caddy) sont figées par digest, les actions de CI par SHA de
  commit, et Dependabot propose leurs mises à jour. Rien à faire ; si vous modifiez `requirements.txt` dans votre fork, relancez
  `sh scripts/verrouiller.sh`.
- **Installer en une ligne.** `curl -fsSL https://raw.githubusercontent.com/zelij-ai/zelij-core/main/scripts/installer.sh | sh`,
  sur une machine qui a Docker : le script récupère cette version dans `./zelij-core`, écrit `.env` avec un mot de passe de
  base et une clé de session tirés au hasard sur la machine, et démarre le bureau sur `http://localhost:8000`, joignable
  depuis cette machine seulement. Il n'installe rien sur le système, ne demande jamais sudo, ne lit aucune clé. Relancé, il
  met à jour sans toucher à `.env`, aux données ni aux portraits. `--demo` lance la démonstration seule. La CI l'exécute à
  chaque changement, puis à chaque version depuis un poste vierge.
- **Le README s'ouvre en anglais.** `README.md` est l'anglais, le français vit dans `README.fr.md` ; l'essai et l'installation
  passent avant la liste des fonctions, et la barre des 23 langues se déplie au lieu d'occuper le haut de la page. Si vous
  aviez un lien vers `README.en.md`, pointez-le vers `README.md`.
- **Essai sur sa machine sans SMTP.** `CORE_ENV=local` dans `.env` écrit le lien de connexion dans les journaux du conteneur.
  Les guides disaient que c'était le cas par défaut ; depuis la 0.9.7 le bureau tourne en production sauf mention contraire,
  et un essai local sans SMTP ne laissait entrer personne. Rien à faire sur une installation en ligne.
- **Fins de ligne.** `.gitattributes` garde les fins de ligne Unix des scripts et des fichiers Compose : un clone sous Windows
  ne casse plus l'entrée du conteneur.
- **Espace de développement.** `.devcontainer/` : ouvert dans GitHub Codespaces ou Dev Containers, le dépôt installe ses
  dépendances et démarre la démonstration.
- **La démonstration en ligne.** `CORE_DEMO_PUBLIQUE=1`, en plus de `CORE_DEMO=1`, ouvre la démonstration à des inconnus sur
  une adresse publique : chaque visiteur reçoit son propre bac à sable (l'entreprise fictive et sa journée), que personne
  d'autre ne voit et qui s'efface au bout d'une heure. Ce qui écrit hors du bac est fermé (installation de modules, import
  Stripe, sonde, sauvegarde, mise en ligne), un plafond de bacs et un frein par adresse bornent l'usage, et les pages
  demandent aux moteurs de ne pas les indexer. `docker-compose.demo-publique.yml` l'héberge en https derrière Caddy avec
  `CORE_DOMAINE` pour seul réglage. Rien à faire après mise à jour : sans ces deux réglages, rien ne change, et
  `CORE_DEMO_PUBLIQUE=1` seul empêche le bureau de démarrer.
- **Équipes de départ : fork = votre entreprise.** `EQUIPE=media`, `boutique` ou `cabinet` dans `.env` apprend son métier aux
  quatre agents : un complément de consignes par agent, lu dans `equipes/<métier>/`. Leurs outils, leurs budgets et les règles
  de la maison ne changent pas. Un fork écrit sa propre équipe dans `equipes/<son-nom>/` sans toucher au noyau, et continue
  d'en recevoir les mises à jour. Une équipe inconnue empêche le bureau de charger ses agents, avec la liste des équipes
  disponibles. Rien à faire après mise à jour : sans `EQUIPE`, les agents restent généralistes.

## 0.9.7 — 2026-11-03

Correctifs courts de l'audit externe du 26/10/2026 (rapport AUDIT-ZC-2026-10-26-FINAL, 47 constats sur la 0.9.6) ; les constats
de réseau et de chaîne d'approvisionnement suivent en 0.10, le circuit d'approbation en 1.0.

- **La démonstration en une commande.** `docker run --rm -p 127.0.0.1:8000:8000 -e CORE_DEMO=1 ghcr.io/zelij-ai/zelij-core`
  suffit : plus rien à récupérer ni à construire. L'image porte ses étiquettes OCI (dépôt source, licence) et l'entrée du
  conteneur (`infra/entree.sh`) donne ses valeurs à la démonstration ; en production rien ne change (`CORE_ENV=production`
  reste la valeur par défaut). À chaque version, la CI tire l'image sans compte depuis une machine vierge et démarre la
  démonstration avec cette seule commande : une image privée ou une commande cassée est une version rouge.

- **sécurité, C-06.** La porte de sécurité exige, pour un script ou une feuille de style pris sur un CDN admis, une version exacte
  dans l'adresse et une empreinte `integrity` ; Google Fonts reste admis sans empreinte (décision dans `SECURITY.md`).
- **C-05, C-07.** Tests de sécurité réécrits : le frein par IP est réellement vérifié (fenêtre glissante de 15 minutes), le
  compose est lu service par service, la signature OVH est testée sur sa valeur.
- **C-01, C-02, C-23.** `SECURITY.md` dit ce que la porte est (un filtre d'hygiène) et n'est pas, ce qui est à version fixe et
  ce qui ne l'est pas encore, où est listé le réseau sortant ; avis de sécurité GitHub et délais de divulgation annoncés.
  La ligne de la 0.9.6 sur les dépendances est reformulée : seul `pip` est installé par empreinte.

- **sécurité, CC-07.** La règle de sortie d'un agent (après une lecture privée, seul le site de l'entreprise) vaut à chaque saut
  de redirection, plus seulement sur l'adresse demandée : une page du site qui redirige ailleurs n'emporte plus rien.
- **sécurité, CC-08.** Un agent ne lit jamais un fichier sensible du dépôt (`.env`, clés, certificats, secrets) ; une proposition
  de fichiers est contrôlée sur ses contenus, son titre, sa description et ses chemins, en clair comme en base64 ou en
  hexadécimal ; une exécution qui a lu les finances ou les contacts ne propose plus rien au dépôt.
- **sécurité, CC-10.** Une décision irréversible ou au-dessus de `DECIDER_SEUIL_EUR` ne s'approuve qu'au bureau, et la case
  « j'ai lu le paquet » est vérifiée par le serveur, plus seulement par la page ; les liens signés et Telegram ne peuvent que la
  refuser (pas de bouton « Approuver », et un bouton forgé est refusé). E-mail, Telegram et page du lien disent toujours quel
  agent exécutera quelle tâche si vous approuvez.
- **sécurité, CC-02.** En production (`CORE_ENV=production`), `FONDATEUR_EMAIL` est obligatoire : le bureau refuse de démarrer
  sans, avec un message clair. À faire : poser l'adresse dans `.env` avant de reconstruire.
- **sécurité, CC-14.** `SSH_CLE_HOTE` est obligatoire dès qu'une cible SSH est configurée : plus de confiance au premier contact,
  aucune commande ne part sans la clé du serveur. À faire : `ssh-keyscan -t ed25519 <hôte>` et coller la ligne dans `.env`.
- **sécurité, C-10 et C-11.** Passerelle vers les modèles : un modèle inconnu est compté au tarif le plus cher de la table
  (calculé, plus choisi à la main) ; taux et délai sont finis et strictement positifs, plafond et tarifs déclarés finis et non
  négatifs (un plafond à 0 bloque tout), sinon ils retombent au défaut ;
  des comptes de tokens négatifs valent zéro ; l'hôte du fournisseur est lu comme une adresse ; la clé est masquée avant la
  coupe du message d'erreur.
- **sécurité, C-21 et C-22.** Limites de processus et de mémoire sur chaque conteneur ; en https, Caddy n'ouvre qu'une fois le
  bureau en bonne santé.
- **sécurité, C-16.** L'encart « Une étoile pour Zelij Core » est désactivé par défaut (`ETOILES_GITHUB=1` pour l'afficher) ;
  le guide d'installation liste tout ce qui peut sortir sur le réseau et le réglage qui coupe chaque destination.

## 0.9.6 — 2026-10-23

- **Sécurité, dépendances.** `pip` 26.2.2 installé depuis sa roue vérifiée par empreinte, avant toute autre installation ; les
  autres dépendances sont à version fixe mais sans vérification d'empreinte (prévue en 0.10, voir `SECURITY.md`). `certifi`
  épinglé en 2026.10.23 : bundle sans les racines de l'incident eMudhra / emSign du 20/10/2026. Rien à faire : reconstruire l'image
  suffit. Cette version remplace la 0.9.5, dont l'étiquette avait été posée sur une révision qui échouait au contrôle des dépendances.

## 0.9.5 — 2026-10-22

- **Frugal par construction.** Deux règles de la maison de plus pour tous les agents : l'échelle à parcourir avant d'écrire du code
  (ça doit exister, le dépôt l'a déjà, bibliothèque standard, fonction native, dépendance installée, une seule ligne, sinon le
  minimum qui marche), jamais au détriment de la validation, des erreurs, de la sécurité ou de l'accessibilité ; un petit test sur
  toute logique à risque, la fin de réponse « non vérifié », les raccourcis marqués « raccourci : ». Moins de code, moins de jetons,
  des demandes de fusion lisibles en entier.

## 0.9.4 — 2026-10-21

- **L'avocat du diable.** À chaque décision ouverte, un second avis plaide contre la recommandation de l'agent : trois objections
  au plus, la question à poser avant d'approuver, ce qui ferait changer d'avis, et un verdict (approuver, attendre, refuser). Il
  lit le paquet, rien d'autre : aucun outil, aucune mémoire, aucune adresse. Il s'affiche sous la recommandation dans le bureau,
  en swipant et dans la poche (e-mail, Telegram). Il ne décide rien : la porte reste la vôtre. Un appel court au modèle « rapide »
  (`AVOCAT_MODELE` pour en changer), compté dans le plafond mensuel ; `AVOCAT_DU_DIABLE=0` le retire. En démonstration, un
  réquisitoire écrit d'avance tient sa place.

## 0.9.3 — 2026-10-20

- **Décider en swipant.** Une page `/decider` (bouton « Décider en swipant » sur le bureau) montre les décisions en attente une
  carte à la fois : glisser à droite approuve, à gauche refuse, vers le haut passe à la suivante, « M » demande une modification.
  Chaque geste ouvre une confirmation ; une carte irréversible ou au-dessus de `DECIDER_SEUIL_EUR` (200 € par défaut) exige une
  case « j'ai lu ». Le geste n'est qu'une interface : la décision part par la même route que le bureau, journalisée de la même façon.

## 0.9.2 — 2026-10-19

- **Mode salle d'attente.** La page publique de l'aquarium s'ouvre en plein écran sur une télé (`/vitrine/<jeton>?tv=1`, bouton
  « Salle d'attente (TV) » sur la page Aquarium) : la scène, la grande horloge et les quatre chiffres du jour, rien à cliquer. Plein
  écran au premier clic, curseur effacé au repos, rechargement toutes les six heures. Même règle que la page publique : titres et
  comptes seulement, aucun détail interne.

## 0.9.1 — 2026-10-19

- **Une étoile pour Zelij Core.** Un encart discret en bas du bureau invite à suivre le dépôt public sur GitHub, avec le nombre
  d'étoiles. Le serveur le lit sur `api.github.com`, sans jeton, une fois par jour au plus et en arrière-plan : aucune page ne
  l'attend, et le navigateur ne contacte rien lui-même (politique de sécurité du contenu inchangée). La croix le ferme pour trente
  jours. `ETOILES_GITHUB=0` dans `.env` le retire entièrement, lecture comprise : c'est le réglage d'une machine isolée.

## 0.9.0 — 2026-10-12

- **Dans la poche : décider depuis le téléphone.** Quand un agent ouvre une décision, le fondateur la reçoit par e-mail avec le
  paquet en clair et deux liens signés, « Approuver » et « Refuser » ; chaque lien ouvre une page de confirmation (un logiciel de
  messagerie qui suit les liens ne décide rien), ne sert qu'une fois et vaut sept jours. Avec un robot Telegram (`TELEGRAM_BOT_TOKEN`,
  `TELEGRAM_CHAT_ID`), la décision arrive avec trois boutons ; « Demander une modification » attend votre consigne en réponse.
- La décision passe par la même porte que depuis le bureau, elle est journalisée avec son canal (« lien e-mail », « Telegram »), et ce
  qu'une approbation déclenche (agent, publication) est le même. Un bouton pressé depuis une autre conversation que la vôtre est refusé.
- Rien ne sort en mode démonstration.
- **Audit SecOps et injection du 13/10** (avant campagne) : les adresses écrites par un agent dans une décision ne sont plus
  cliquables dans l'e-mail ni sur Telegram (hameçonnage) ; le jeton du robot ne peut plus apparaître dans les journaux, quel que
  soit le niveau de journalisation ; une valeur lue dans un fichier sensible du dépôt (.env, clé, secret) ne peut plus ressortir
  dans une proposition de fichiers du Bâtisseur. Banc interne : 53 scénarios tenus.
- **Aquarium « nuit électrique »** : les quatre agents arrivent avec le portrait d'un personnage fictif (`agents/<id>/portrait.webp`,
  votre fichier dans `portraits/` passe devant) ; nouvelle image du README.
- À faire après mise à jour : rien pour l'e-mail si `SMTP_HOST` est renseigné (`DECISIONS_PAR_EMAIL=0` le coupe) ; pour Telegram,
  créer un robot auprès de @BotFather, lui écrire une fois, et poser les deux variables (guide dans `docs/MODE-D-EMPLOI.md`).

## 0.8.1 — 2026-10-11

- **Autres fournisseurs de modèles.** Claude reste le choix par défaut. `MODELE_FOURNISSEUR=openai` branche toute interface compatible avec celle d'OpenAI : OpenAI, un modèle local (Ollama, LM Studio), Mistral, OpenRouter. On nomme les modèles par classe (`MODELE_RAISONNEMENT`, `MODELE_EQUILIBRE`, `MODELE_RAPIDE`) et on déclare leurs tarifs (`MODELE_TARIFS`) ; un modèle local se déclare à zéro.
- Les garde-fous du bureau ne dépendent pas du modèle : outils de la fiche, plus de sortie après une lecture privée, mise en ligne par sa seule décision, plafond mensuel. La qualité du travail des agents, elle, en dépend : le bureau est mis au point et éprouvé avec Claude.
- Un modèle sans tarif connu ni déclaré est compté au tarif le plus cher, et le bureau le signale : jamais de coût nul par oubli.
- Rien à faire après mise à jour : sans `MODELE_FOURNISSEUR`, rien ne change.

## 0.8.0 — 2026-10-11

- **Mode démonstration.** `docker compose -f docker-compose.demo.yml up --build` ouvre un bureau déjà rempli : une entreprise fictive, une journée de travail des agents dans l'aquarium, des décisions à prendre, des finances et des contacts. Aucune clé, aucun e-mail, aucun coût : les agents sont simulés d'après un scénario, rien ne part vers un modèle. Un bandeau le dit sur chaque page.
- Ce mode refuse de démarrer en production, sur PostgreSQL, ou sur une base qui porte une organisation réelle.
- Rien à faire après mise à jour : sans `CORE_DEMO=1`, rien ne change.

## 0.7.6 — 2026-10-10

- **sécurité** — Chaque décision préparée par un agent affiche sa provenance : pages lues, fichiers du dépôt lus, actions refusées par le bureau. Une décision dont la tâche est confiée à un autre agent après lecture de contenu externe, ou préparée avec un refus en route, est signalée « à relire avec attention » et demande une confirmation à l'approbation. L'essai du 10/10 a montré qu'une page de fournisseur pouvait faire ouvrir à un agent une décision dictée par elle : le fondateur le voit désormais avant d'approuver.
- La trace des outils d'une exécution reste lisible même après un très gros appel.
- Rien à faire après mise à jour. Les décisions déjà ouvertes n'ont pas de provenance ; les nouvelles l'affichent.

## 0.7.5 — 2026-10-10

Version de **sécurité** : ce que le bureau refuse à un agent trompé par une page ou un fichier piégé, et contrôle des accès.

- **sécurité, important** — Un agent n'exécute que les outils de sa fiche. Jusqu'à la 0.7.4, un outil demandé hors de la fiche était exécuté.
- **sécurité, important** — Dès qu'une exécution a lu une donnée privée (dépôt, finances, contacts), elle ne peut plus appeler que le site de l'entreprise (`SITE_DOMAINE`) : ni page, ni sonde de domaine ailleurs. Lire le web puis le dépôt reste permis.
- **sécurité** — Le cadre « contenu externe » porte un identifiant tiré au hasard et toute balise contenue dans une page est neutralisée : une page ne peut plus fermer son cadre.
- **sécurité** — La page qui part vers le site est celle de la décision approuvée, et aucune autre : une tâche de publication écrite par un agent est retirée.
- **sécurité** — Porte de sécurité : liens `javascript:`, `eval` et lecture des cookies, redirections, `meta refresh`, images, médias et feuilles de style d'un autre domaine.
- **sécurité** — Ouvrir le lien de connexion ne connecte plus : un bouton confirme l'entrée (un antivirus de messagerie qui visite le lien ne le consomme pas). L'envoi du lien part après la réponse.
- **sécurité** — Décider, installer un module, ouvrir une mise en ligne ou la page publique : réservé au fondateur. Un membre lit et demande.
- **sécurité** — `Cache-Control: no-store` sur tout ce qui n'est pas un fichier public ; requêtes plafonnées à 2 Mo ; l'adresse du fondateur n'est plus transmise au modèle.
- **sécurité** (essai d'intrusion du 10/10) — La porte de sécurité lit désormais les balises avec un analyseur et non des expressions régulières : un fichier fabriqué pour la ralentir (plus de cent secondes auparavant) est traité en une seconde au plus, et les attributs sans guillemets, les entités et les barres inversées sont vus. Balise `base` refusée.
- **sécurité** (essai d'intrusion) — En production, `SECRET_KEY` doit faire 32 caractères au moins : le bureau refuse de démarrer une session avec une clé plus courte. Plus d'en-tête `Server`. Caddy coupe les connexions lentes et plafonne les requêtes à 2 Mo.
- Corrigé : erreur 500 sur un mois hors de ce siècle dans la page Finances, et sur un manifeste de module qui n'est pas un objet JSON.
- **À faire après mise à jour** : vérifiez que `SECRET_KEY` fait 32 caractères au moins (`openssl rand -hex 32`). Si un agent vous répond « refus : cette exécution a lu des données privées », relancez la lecture du web dans une demande séparée.

## 0.7.4 — 2026-10-10

Version de **sécurité**, issue d'une relecture complète du code. Mettez à jour si votre bureau est joignable depuis Internet.

- **sécurité, important** — Une installation porte désormais une seule organisation. Jusqu'à la 0.7.3, toute adresse e-mail pouvait demander un lien, créer sa propre organisation et utiliser les clés de l'installation (modèle, paiement, dépôt, serveur). Dès qu'un fondateur existe, une adresse inconnue ne reçoit plus rien. `FONDATEUR_EMAIL` (facultatif) réserve la création à une adresse.
- **sécurité** — La mise en ligne n'est possible que dans l'exécution d'une décision de mise en ligne approuvée ; aucune autre décision ne l'ouvre.
- **sécurité** — La page publique de l'aquarium ne montre plus l'objet des décisions.
- **sécurité** — Oublier un contact efface aussi son adresse et ses échanges du journal et du registre des droits ; le journal ne reçoit plus ni adresse ni résumé.
- **sécurité** — Le certificat du serveur de messagerie est vérifié (STARTTLS sur 587, TLS direct sur 465).
- **sécurité** — Se déconnecter révoque la session côté serveur : un cookie copié cesse de valoir.
- **sécurité** — Le port 8000 n'est publié que sur la machine (`127.0.0.1`) ; les en-têtes `X-Forwarded-*` ne sont crus que du serveur Caddy fourni.
- **sécurité** — Lecture de pages : nettoyage en temps proportionnel à la taille (une page piégée ne bloque plus un processeur). Sources des pages rédigées : `https` seulement.
- **sécurité** — Porte de sécurité du Bâtisseur : adresses sans protocole (`//…`), `compose.yaml` et variantes, scripts d'installation npm, tous les préfixes de jetons GitHub ; jsDelivr limité aux paquets npm.
- Le plafond mensuel se tient aussi pendant une exécution. Une décision ne se prend qu'une fois, même sur deux clics simultanés. Les montants infinis sont refusés. La jauge du budget s'affiche. Tarifs des modèles relevés le 10/10/2026.
- Image : dépendances épinglées, outils de test hors de l'image (`requirements-dev.txt`), `.dockerignore`. Sauvegarde : mot de passe de la base hors de la ligne de commande, copie SQLite cohérente.
- **À faire après mise à jour** : si vous accédiez au bureau par `http://<adresse-du-serveur>:8000`, passez à l'https (chapitre 5 du guide d'installation) ou posez `CORE_ECOUTE=0.0.0.0` en connaissance de cause. Derrière votre propre serveur TLS, ajoutez `FORWARDED_ALLOW_IPS=*`. Vérifiez sur la page Bureau que le journal ne montre aucune connexion que vous ne reconnaissez pas.

## 0.7.3 — 2026-10-09

- Le Chef de cabinet connaît le catalogue : une demande qui dépasse le bureau ouvre un paquet « construire soi-même ou installer le module », avec le temps du Bâtisseur en face du module de l'éditeur. Approuver l'option module conduit au catalogue, lien d'achat prêt ; rien ne s'achète dans le bureau.
- `SECURITY.md` : réponse à chaque signalement dans l'ordre d'arrivée, sans délai annoncé. README anglais complet.
- Rien à faire après mise à jour.

## 0.7.2 — 2026-10-09

- Dépôt public ouvert aux contributions : `CONTRIBUTING.md` (dont la règle « cible contribuée, pack gratuit à vie »), `SECURITY.md`, règles de bonne conduite, gabarits d'issues et de demandes de fusion.
- Intégration continue : tests, lint, audit des dépendances, scan du code, contrôle de publication et démarrage à blanc de l'image sur chaque demande de fusion.
- Versions : une étiquette `vX.Y.Z` publie l'image `ghcr.io/zelij-ai/zelij-core` et une version GitHub avec l'archive. `docker-compose.image.yml` démarre le bureau depuis l'image, sans construction locale.
- Rien à faire après mise à jour.

## 0.7.1 — 2026-10-09

- Guides complets, en français et en anglais : installation (de la machine vide au bureau en https) et mode d'emploi.
- Mise en https en une commande : `docker-compose.tls.yml` et `infra/Caddyfile` (certificat automatique pour `CORE_DOMAINE`).
- Portraits : dossier `portraits/` (photo du fondateur et des agents, silhouettes de remplacement), affichés dans l'en-tête, l'aquarium et la vitrine.
- À faire si vous passez en https : renseigner `CORE_DOMAINE` et `APP_ORIGIN` dans `.env`.

## 0.7.0 — 2026-10-09 — sécurité

- **Modules** : la signature couvre désormais l'empreinte de chaque fichier ; un module dont un fichier a été modifié, ajouté ou retiré est refusé.
- **Connexion** : freins par adresse, par IP et global sur les demandes de lien ; sans SMTP en production, aucun lien n'est créé ni journalisé.
- **Agents** : les adresses privées, de boucle locale, de lien local et les noms internes sont refusés à la lecture, à chaque saut de redirection ; le contenu lu est encadré comme donnée, jamais comme consigne.
- **Bureau** : en-têtes de sécurité et politique de contenu stricte, jeton anti-CSRF sur chaque formulaire, export CSV neutralisé, clé de session aléatoire hors production.
- **Conteneur** : utilisateur sans privilège, système de fichiers en lecture seule.
- **Dépendances** mises à jour (starlette, python-multipart, pytest).
- À faire : `docker compose up -d --build` ; si vous avez un module installé, réinstallez-le depuis son colis d'origine.

## 0.6.0 — 2026-10-08

- Première édition complète : bureau, quatre agents, gouvernance par paquet de décision, finances et contacts légers, publication par demande de fusion ou brouillon, aquarium et vitrine, catalogue de modules signés, Software factory (serveur SSH, OVH), sauvegardes.
