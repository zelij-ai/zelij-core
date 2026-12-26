# Zelij Core sur AWS (instance EC2)

[English](AWS.en.md)

Ce guide installe le bureau sur une instance EC2 Amazon Linux 2023, en https, avec une adresse qui ne change pas et des liens de connexion qui partent par e-mail. Il complète [docs/INSTALLATION.md](INSTALLATION.md) et ne le remplace pas : la configuration du bureau, les sauvegardes et les mises à jour y sont décrites une fois pour toutes.

Il vient d'une installation réelle sur une instance à 1 Go de mémoire. Tout ce qui a dû être fait à la main ce jour-là est ici, dans l'ordre.

Dans les commandes, remplacez ce qui est en majuscules : `SG_ID` (groupe de sécurité), `INSTANCE_ID`, `REGION` (par exemple `eu-north-1`), `VOTRE_IP`. Les commandes `aws` se lancent depuis votre poste ou depuis CloudShell, pas depuis l'instance ; la console AWS fait la même chose à la souris.

## 1. Ce qu'il vous faut

| Besoin | Remarque |
|---|---|
| Une instance EC2 Amazon Linux 2023, x86_64 ou arm64 | 2 Go de mémoire sont confortables (`t3.small`). Avec 1 Go (`t3.micro`), le bureau tourne à condition d'avoir un fichier d'échange : le script du chapitre 4 le crée |
| Le disque | Les 8 Go par défaut de l'image Amazon Linux 2023 suffisent pour démarrer (bureau, base, Caddy, un site statique). Prévoyez plus au lancement si vous gardez longtemps les sauvegardes sur la machine |
| Un nom de domaine | Un enregistrement `A` vers l'adresse de l'instance (chapitre 3) |
| Une clé de modèle | Comme partout ailleurs : voir docs/INSTALLATION.md, chapitre 3 |

Gardez les métadonnées de l'instance en IMDSv2 exigé, le réglage par défaut des instances récentes : le bureau n'en a pas besoin.

Les comptes AWS récents au palier gratuit n'ouvrent qu'une région et pas tous les services. Avant de suivre les chapitres 3 et 6, vérifiez dans la console que les adresses IP élastiques et Amazon SES sont proposés à votre compte.

## 2. Ouvrir les ports

Le bureau en https demande deux ports ouverts à tous : 80, pour la délivrance du certificat et la redirection, et 443. Le port 22 ne s'ouvre qu'à votre adresse.

```bash
aws ec2 authorize-security-group-ingress --region REGION --group-id SG_ID --protocol tcp --port 80 --cidr 0.0.0.0/0
aws ec2 authorize-security-group-ingress --region REGION --group-id SG_ID --protocol tcp --port 443 --cidr 0.0.0.0/0
aws ec2 authorize-security-group-ingress --region REGION --group-id SG_ID --protocol tcp --port 22 --cidr VOTRE_IP/32
```

N'ouvrez pas le port 8000 : derrière Caddy, il n'est plus publié sur la machine.

L'adresse de votre poste change avec le réseau (bureau, domicile, partage de connexion). Quand elle change, SSH n'aboutit plus alors que le bureau répond : mettez la règle du port 22 à jour avec la nouvelle adresse.

## 3. Une adresse qui ne change pas

L'adresse publique d'une instance EC2 change à chaque arrêt suivi d'un démarrage. Le domaine ne pointe alors plus vers la machine, le certificat ne se renouvelle plus et les liens de connexion mènent ailleurs. Une adresse IP élastique règle la question :

```bash
aws ec2 allocate-address --region REGION --domain vpc
aws ec2 associate-address --region REGION --instance-id INSTANCE_ID --allocation-id eipalloc-VOTRE_ALLOCATION
```

La première commande affiche l'identifiant `eipalloc-…` à reporter dans la seconde. Créez ensuite l'enregistrement `A` de votre domaine vers cette adresse. AWS facture les adresses IPv4 publiques, élastiques ou non : regardez le tarif de votre compte avant de laisser tourner.

Sans adresse élastique, il reste le DNS dynamique : un service qui remet l'enregistrement à jour à chaque démarrage de l'instance. C'est à vous de l'installer et de le surveiller ; ce guide ne le fournit pas.

## 4. Préparer l'instance

Amazon Linux 2023 fournit Docker par `dnf`, mais pas le plugin `docker compose`. Le script `scripts/preparer-ec2.sh` installe les deux, ajoute votre compte au groupe `docker` et crée un fichier d'échange de 1 Go s'il n'y en a aucun. Connecté à l'instance :

```bash
curl -fsSLO https://raw.githubusercontent.com/zelij-ai/zelij-core/main/scripts/preparer-ec2.sh
less preparer-ec2.sh
sudo sh preparer-ec2.sh
```

Lisez-le avant de le lancer, il est court. Le plugin Compose est une version fixée, téléchargée chez Docker et refusée si son empreinte SHA-256 n'est pas celle écrite dans le script. Le script ne touche ni au groupe de sécurité, ni à l'adresse IP, ni à votre compte AWS. Relancé, il ne refait que ce qui manque. `ZELIJ_SWAP_MO=0` le prive de fichier d'échange, `ZELIJ_SWAP_MO=2048` en demande 2 Go.

Déconnectez-vous puis reconnectez-vous : votre compte parle alors à Docker sans `sudo`.

## 5. Installer le bureau, puis le mettre en https

```bash
curl -fsSL https://raw.githubusercontent.com/zelij-ai/zelij-core/main/scripts/installer.sh | sh
```

Le bureau démarre dans `./zelij-core`, joignable depuis l'instance seulement. Pour le mettre en ligne, ouvrez `zelij-core/.env` :

```bash
# à renseigner
FONDATEUR_EMAIL=vous@votre-domaine.fr
CORE_DOMAINE=bureau.votre-domaine.fr
APP_ORIGIN=https://bureau.votre-domaine.fr
# à supprimer : la ligne CORE_ENV=local écrite par le script d'installation
# à remplacer : la ligne COMPOSE_FILE, pour ajouter Caddy
COMPOSE_FILE=docker-compose.yml:docker-compose.image.yml:docker-compose.tls.yml
```

Renseignez aussi la clé du modèle et le SMTP (chapitre 6), puis :

```bash
cd zelij-core && docker compose up -d
```

La ligne `CORE_ENV=local` sert à l'essai sur une machine que vous êtes seul à joindre : le lien de connexion s'écrit alors dans les journaux (`docker compose logs core-app | grep /connexion/`), aucun e-mail ne part et la sauvegarde quotidienne ne tourne pas. Un bureau ouvert sur Internet ne reste pas dans ce mode.

Vérification : `https://bureau.votre-domaine.fr/healthz` répond, et `http://` redirige vers `https://`. Si le certificat n'arrive pas, c'est presque toujours le port 80 fermé ou le domaine qui ne pointe pas encore vers l'instance. Le détail de ce que fait `docker-compose.tls.yml` est dans docs/INSTALLATION.md, chapitre 5.

## 6. Les liens de connexion par Amazon SES

En production, le bureau n'envoie les liens de connexion que par SMTP, et la sauvegarde quotidienne ne tourne pas tant que le bureau reste en `CORE_ENV=local`. Sur AWS, Amazon SES fait le SMTP :

1. Dans la console SES de votre région, vérifiez l'identité d'envoi : votre domaine, ou à défaut une adresse.
2. Créez des identifiants SMTP (« SMTP settings », « Create SMTP credentials »). Ce ne sont pas vos clés d'accès AWS : SES fabrique un identifiant et un mot de passe réservés à l'envoi.
3. Un compte SES neuf est en « bac à sable » : il n'écrit qu'aux adresses vérifiées. Pour un bureau à un seul fondateur, vérifier votre propre adresse suffit ; pour écrire à d'autres, demandez la sortie du bac à sable.

```bash
# dans .env
SMTP_HOST=email-smtp.REGION.amazonaws.com
SMTP_PORT=587
SMTP_USERNAME=identifiant-smtp-de-ses
SMTP_PASSWORD=mot-de-passe-smtp-de-ses
SMTP_FROM_EMAIL=bureau@votre-domaine.fr
```

`SMTP_FROM_EMAIL` doit appartenir à l'identité vérifiée. Tout autre service SMTP convient aussi : rien dans le bureau n'est propre à SES.

## 7. Arrêter l'instance quand elle ne sert pas (facultatif)

Pour ménager un crédit ou un palier gratuit, une alarme CloudWatch peut arrêter l'instance après une heure sans activité :

```bash
aws cloudwatch put-metric-alarm --region REGION --alarm-name zelij-core-arret-inactif \
  --namespace AWS/EC2 --metric-name CPUUtilization --dimensions Name=InstanceId,Value=INSTANCE_ID \
  --statistic Average --period 300 --evaluation-periods 12 --threshold 2 --comparison-operator LessThanThreshold \
  --alarm-actions arn:aws:automate:REGION:ec2:stop
```

Mesurez ce que cela coûte : tant que personne ne rallume l'instance, le bureau est hors ligne, le site que le Bâtisseur déploie sur la même machine aussi, les tâches planifiées ne tournent pas et la sauvegarde de la nuit n'a pas lieu. Avec une adresse élastique, l'instance retrouve son adresse au redémarrage ; sans elle, voyez le chapitre 3.

Dans la console, l'arrêt décidé par l'alarme s'affiche comme un arrêt demandé par l'utilisateur. Une alarme n'agit qu'à un changement d'état : après le premier redémarrage, laissez passer un cycle et vérifiez qu'elle arrête de nouveau l'instance.

## 8. Ce que ce guide ne couvre pas

- La mise en ligne du site sur S3 et CloudFront : les cibles de déploiement du Bâtisseur sont aujourd'hui `ssh` et `ovh`.
- Amazon Bedrock comme fournisseur de modèle.
- Une base gérée (RDS) : le bureau utilise le PostgreSQL de son propre fichier Compose.

## Dépannage

| Ce que vous voyez | Ce qu'il faut regarder |
|---|---|
| `docker: 'compose' is not a docker command` | Le chapitre 4 n'a pas été fait, ou pas jusqu'au bout |
| `permission denied` sur le socket Docker | Vous ne vous êtes pas reconnecté après le script |
| Le bureau redémarre en boucle sur une instance à 1 Go | `swapon --show` : s'il n'affiche rien, relancez le script |
| Le certificat n'arrive pas | Port 80 fermé dans le groupe de sécurité, ou domaine qui pointe ailleurs |
| Le bureau ne répond plus après un arrêt puis un démarrage | L'adresse a changé : chapitre 3 |
| SSH n'aboutit plus alors que le bureau répond en https | L'adresse de votre poste a changé : mettez à jour la règle du port 22 (chapitre 2) |
| Aucun lien de connexion reçu | SES en bac à sable et adresse non vérifiée, ou `SMTP_FROM_EMAIL` hors de l'identité vérifiée |
