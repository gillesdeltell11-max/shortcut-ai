# shortcut.ai — guide de démarrage

Chaque matin, une automatisation GitHub :

1. lit les flux RSS de veille (`config.yaml`) ;
2. demande à l'IA de choisir le sujet le plus utile et de rédiger un carrousel de 3 à 5 images ;
3. fabrique les images (1080 × 1350) ;
4. t'envoie une **demande de validation** (pull request) avec l'aperçu et la légende.

Tu valides depuis l'application GitHub sur ton téléphone (2 minutes) → le post part sur Instagram.
Tu refuses → rien n'est publié.

Compte environ **1 heure de mise en place**, une seule fois.

---

## Étape 1 — Le compte Instagram (10 min, sur ton téléphone)

1. Compte créé : **@shortcut.ai**. Si tu changes un jour de nom, modifie aussi `compte: nom:` dans `config.yaml`.
2. **Paramètres → Type de compte et outils → Passer à un compte professionnel → Créateur**,
   catégorie « Éducation » ou « Science et technologie ». Indispensable pour la publication automatique.
3. Bio proposée :

   ```
   L'IA sans prise de tête 🧠⚡
   1 astuce concrète par jour · prompts à copier
   Contenu préparé avec l'aide de l'IA, relu par un humain
   ```
4. Photo de profil : un carré orange arrondi sur fond bleu nuit, comme le logo des visuels.

## Étape 2 — Le dépôt GitHub (10 min, sur ordinateur)

1. Crée un compte sur github.com (gratuit) et installe l'application **GitHub** sur ton téléphone.
2. Crée un dépôt **public** nommé `shortcut-ai`.
   *Public* est nécessaire : Instagram doit pouvoir télécharger les images à une adresse publique,
   et les aperçus doivent s'afficher dans l'appli. Tes clés restent secrètes (étape 5),
   seuls le code et les futurs posts sont visibles.
3. Envoie les fichiers de cette archive dans le dépôt (avec Git) :

   ```bash
   cd shortcut-ai
   git init -b main
   git add .
   git commit -m "Démarrage"
   git remote add origin https://github.com/<ton-identifiant>/shortcut-ai.git
   git push -u origin main
   ```
   ⚠️ Le dossier caché `.github/` doit bien être envoyé : c'est lui qui contient les automatisations.

## Étape 3 — La clé de l'IA (5 min)

1. Sur **console.anthropic.com**, crée un compte, ajoute quelques euros de crédit.
2. **Fixe une limite de dépenses mensuelle** (par ex. 5 €) : tu ne pourras jamais dépasser ce montant.
3. Crée une clé API et garde-la pour l'étape 5 (ne la colle jamais dans une conversation ni dans le code).

## Étape 4 — L'accès à Instagram via Meta (20 min, sur ordinateur)

1. Sur **developers.facebook.com**, crée un compte développeur, puis une application (type « Entreprise »).
2. Ajoute le produit **« API Instagram » avec connexion Instagram** (pas besoin de page Facebook).
3. Dans la section de configuration de l'API, connecte ton compte @shortcut.ai et
   **génère un jeton d'accès** (permissions de publication de contenu).
   Pour ton propre compte, l'accès « Standard » suffit : pas de validation de l'application par Meta.
4. Note l'**identifiant du compte Instagram** (un nombre) affiché à côté du jeton.

L'interface de Meta change souvent : si un intitulé diffère, cherche « Instagram API with Instagram Login ».

## Étape 5 — Ranger les secrets dans GitHub (5 min)

Dans le dépôt : **Settings → Secrets and variables → Actions → New repository secret**.

| Nom du secret | Contenu |
|---|---|
| `ANTHROPIC_API_KEY` | la clé de l'étape 3 |
| `IG_TOKEN` | le jeton Instagram de l'étape 4 |
| `IG_USER_ID` | l'identifiant numérique de l'étape 4 |
| `GH_PAT` | *(facultatif, voir ci-dessous)* |

**`GH_PAT`** sert à renouveler automatiquement le jeton Instagram (qui expire au bout de 60 jours).
Crée-le dans **ton profil GitHub → Settings → Developer settings → Fine-grained tokens**,
limité au dépôt `shortcut-ai`, avec la permission **Secrets : Read and write**.
Sans lui, il faudra regénérer le jeton Instagram à la main tous les 2 mois.

## Étape 6 — Autoriser les automatisations (2 min)

Dans le dépôt : **Settings → Actions → General**, tout en bas :

- **Workflow permissions** → cocher *Read and write permissions* ;
- cocher *Allow GitHub Actions to create and approve pull requests* ;
- **Save**.

## Étape 7 — Premier test

1. Onglet **Actions → « 1 - Préparer le post du jour » → Run workflow**.
2. Environ 3 minutes plus tard, une demande de validation apparaît dans l'onglet **Pull requests**.
3. Regarde l'aperçu, vérifie la source, puis **Merge pull request**.
4. L'action « 3 - Publier sur Instagram » se lance : le carrousel est en ligne en 1 à 2 minutes.

---

## La routine quotidienne (2 minutes)

Vers 6 h, tu reçois une notification GitHub « À valider : … ».

- ✅ **Merge** : publié.
- ❌ **Close** : rien n'est publié.
- ✏️ **Corriger** : dans la demande, onglet *Files changed* → ouvre `post.json` → modifie le texte →
  enregistre. Les images et la légende se refont toutes seules en 2 minutes, puis tu valides.

Ce qu'il faut vérifier en 30 secondes : le sujet correspond-il bien à la source ?
Aucun chiffre ou prix inventé ? Le prompt fonctionne-t-il vraiment ?

## Réglages utiles (`config.yaml`)

- `flux` : ajoute ou retire des flux RSS (blogs officiels d'éditeurs de préférence).
- `themes_secours` : sujets utilisés les jours sans actualité intéressante.
- `modele` : modèle d'IA utilisé.
- Heure de préparation : ligne `cron` dans `.github/workflows/1-preparer.yml` (en heure UTC).

## Les garde-fous déjà en place

- L'IA a pour consigne de ne rien affirmer qui ne soit pas dans l'article source, de ne jamais
  recopier de phrase, et d'éviter les sujets médicaux, juridiques, financiers et politiques.
- La source est citée dans chaque légende.
- Chaque post porte la mention « préparé avec l'aide de l'IA, relu par un humain » :
  elle n'est vraie que si tu relis vraiment avant de valider.
- Les visuels n'imitent aucune marque (« capture illustrative »).
- Un seul post est publié par validation, et rien ne part sans ton clic.
- Product Hunt n'est volontairement pas dans les flux : ses conditions interdisent l'usage
  commercial de son API sans accord.

## En cas de problème

- **Pas de demande de validation** : onglet Actions → ouvre l'exécution en rouge → lis le message d'erreur.
- **« Erreur Instagram 190 »** : jeton expiré → regénère-le (étape 4) et mets à jour `IG_TOKEN`.
- **« Erreur Instagram » sur la version** : Meta a retiré une version de l'API → change
  `version_api` dans `config.yaml`.
