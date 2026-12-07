# Équipes de départ

Une équipe de départ apprend son métier aux quatre agents de Zelij Core. Elle ne change ni leurs outils, ni leurs budgets, ni
les règles de la maison : elle ajoute à chacun ce qu'il doit savoir pour travailler dans votre secteur.

| Équipe | Pour qui | Réglage |
|---|---|---|
| [Média en ligne](media/equipe.md) | un site d'actualité ou de contenu qui vit de son audience | `EQUIPE=media` |
| [Boutique en ligne](boutique/equipe.md) | un commerce qui vend ses produits sur son propre site | `EQUIPE=boutique` |
| [Cabinet et services](cabinet/equipe.md) | un indépendant ou une petite structure qui vend son temps | `EQUIPE=cabinet` |

Sans réglage, les agents restent généralistes.

## Écrire la vôtre

1. Créez un dossier `equipes/<votre-nom>/` (lettres minuscules, chiffres, tirets).
2. Ajoutez `equipe.md` avec son en-tête : `id` (le nom du dossier), `nom`, `pour`.
3. Ajoutez un fichier par agent à former : `chef-de-cabinet.md`, `croissance.md`, `finances-clients.md`, `batisseur.md`.
   Chacun commence par un titre `## Dans ce métier : …` et tient en quelques règles concrètes. Un agent sans fichier garde
   ses consignes d'origine.
4. Posez `EQUIPE=<votre-nom>` dans `.env` et relancez le bureau.

Vos fichiers vivent à côté du noyau : vous continuez de recevoir ses mises à jour sans conflit.
