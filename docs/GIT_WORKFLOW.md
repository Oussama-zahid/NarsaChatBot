# Guide de collaboration Git — NARSA Chatbot

Ce guide décrit comment les deux membres travaillent en parallèle sans écraser le travail de l'autre.

## 1. Stratégie de branches

```text
main               ●───────────────────────────●──────────►   versions stables (tags v0.1.0, v1.0.0…)
                    \                         /
develop              ●────●─────────●────────●────────────►   intégration
                      \  / \       /        /
feature/frontend       ●●   \     /        /
feature/backend              ●───●        /
feature/ai-engine     ●──────●───●───────●
```

| Branche | Rôle | Qui écrit dessus |
|---------|------|------------------|
| `main` | Versions stables, démontrables | Personne directement : uniquement par PR depuis `develop` |
| `develop` | Intégration des développements | Personne directement : uniquement par PR depuis une `feature/*` |
| `feature/frontend` | Interface utilisateur | Membre 1 |
| `feature/backend` | API Backend | Membre 1 |
| `feature/ai-engine` | Moteur IA | Membre 2 |

Règles d'or :

1. **On ne commite jamais directement sur `main` ni sur `develop`.**
2. **Chaque membre travaille uniquement sur sa branche et dans ses dossiers.**
3. **On récupère `develop` régulièrement** (au moins chaque matin) dans sa branche.
4. **Toute intégration passe par une Pull Request relue par l'autre membre.**

> Les branches `feature/*` sont des branches **de longue durée** : elles ne sont pas supprimées
> après la fusion d'une PR. Pour une tâche ponctuelle, vous pouvez aussi créer une sous-branche
> courte, par exemple `feature/ai-engine-chunking`, partant de `develop`.

## 2. Mise en place initiale (une seule fois)

### 2.1 Créateur du dépôt

Voir la section [8. Initialisation du dépôt](#8-initialisation-du-dépôt-et-publication-sur-github).

### 2.2 Cloner le dépôt (chaque membre)

```bash
git clone https://github.com/<organisation-ou-utilisateur>/narsa-chatbot.git
cd narsa-chatbot

# Configurer son identité (si ce n'est pas déjà fait)
git config --global user.name  "Prénom Nom"
git config --global user.email "adresse@exemple.com"

# Lister toutes les branches, locales et distantes
git branch -a
```

### 2.3 Se placer sur sa branche

```bash
# Membre 1
git checkout feature/frontend
git checkout feature/backend

# Membre 2
git checkout feature/ai-engine
```

Si la branche existe sur GitHub mais pas encore en local, `git checkout <branche>` la crée
automatiquement et la relie à `origin/<branche>`.

## 3. Créer une branche

```bash
# Toujours partir d'un develop à jour
git checkout develop
git pull origin develop

# Créer la branche et s'y placer
git checkout -b feature/ai-engine-chunking

# La publier sur GitHub et la relier à la branche distante
git push -u origin feature/ai-engine-chunking
```

## 4. Récupérer les dernières modifications

À faire **avant de commencer à travailler** et **avant d'ouvrir une Pull Request** :

```bash
# 1. Sauvegarder (commiter) son travail en cours
git status
git add <fichiers>
git commit -m "wip: ..."

# 2. Mettre à jour sa propre branche
git checkout feature/ai-engine
git pull origin feature/ai-engine

# 3. Intégrer les nouveautés de develop dans sa branche
git pull origin develop
#    équivalent à : git fetch origin && git merge origin/develop

# 4. Publier le résultat
git push origin feature/ai-engine
```

Comme chaque membre travaille dans ses propres dossiers, ces fusions se font en général
sans conflit.

## 5. Envoyer son travail : add, commit, push

```bash
# Voir ce qui a changé
git status
git diff

# Ajouter les fichiers voulus (préférer des chemins précis à « git add . »)
git add ai-engine/nlp/
git add ai-engine/requirements.txt

# Vérifier ce qui sera commité : aucun .env, dataset ou modèle ne doit apparaître
git status

# Commiter avec un message clair
git commit -m "feat(ai-engine): ajoute le prétraitement des textes"

# Envoyer sur GitHub
git push origin feature/ai-engine
```

### Convention des messages de commit

Format : `type(module): description courte à l'impératif`

| Type | Usage | Exemple |
|------|-------|---------|
| `feat` | Nouvelle fonctionnalité | `feat(backend): ajoute la route /api/chat` |
| `fix` | Correction de bug | `fix(frontend): corrige le défilement des messages` |
| `docs` | Documentation | `docs: met à jour le contrat d'API` |
| `refactor` | Restructuration sans changement de comportement | `refactor(ai-engine): isole le chargement du modèle` |
| `test` | Tests | `test(backend): ajoute les tests de validation` |
| `chore` | Configuration, dépendances | `chore: met à jour .gitignore` |

Modules : `frontend`, `backend`, `ai-engine`, `docs`.

## 6. Créer une Pull Request

1. Mettre sa branche à jour avec `develop` (section 4) et la pousser.
2. Sur GitHub : onglet **Pull requests** → **New pull request**.
3. Choisir **base : `develop`** ← **compare : `feature/ai-engine`**.
4. Remplir la description (le modèle `.github/pull_request_template.md` s'affiche automatiquement).
5. Assigner l'autre membre comme **Reviewer**.
6. Cliquer sur **Create pull request**.

Avec [GitHub CLI](https://cli.github.com/) :

```bash
gh pr create --base develop --head feature/ai-engine \
  --title "feat(ai-engine): prétraitement des textes" \
  --body "Description des changements"
```

## 7. Fusionner dans `develop`, puis dans `main`

### 7.1 Fusionner une PR dans `develop`

1. Le relecteur lit le code, commente, puis clique sur **Approve**.
2. Si GitHub signale des conflits, l'auteur les résout (section 9).
3. Cliquer sur **Merge pull request** en choisissant **Create a merge commit**.

> Avec des branches `feature/*` de longue durée, **évitez « Squash and merge »** : cela réécrit
> les commits et provoque des conflits répétés lors des fusions suivantes.

Après la fusion, chaque membre met à jour son poste :

```bash
git checkout develop
git pull origin develop

git checkout feature/ai-engine
git merge develop
git push origin feature/ai-engine
```

### 7.2 Intégrer `develop` dans `main` (release)

À faire **ensemble**, quand `develop` est stable et testé de bout en bout.

Méthode recommandée : une Pull Request **base : `main`** ← **compare : `develop`**, relue par
les deux membres, puis fusionnée. Ensuite, créer un tag de version :

```bash
git checkout main
git pull origin main
git tag -a v0.1.0 -m "Version 0.1.0 : premier prototype"
git push origin v0.1.0

# Revenir travailler sur sa branche
git checkout feature/ai-engine
```

Méthode en ligne de commande (si la protection de `main` n'est pas activée) :

```bash
git checkout develop && git pull origin develop
git checkout main    && git pull origin main
git merge --no-ff develop -m "release: v0.1.0"
git push origin main
```

## 8. Initialisation du dépôt et publication sur GitHub

À réaliser **une seule fois**, par le membre qui crée le dépôt.

### 8.1 Créer le dépôt sur GitHub

Sur https://github.com/new :
- Nom : `narsa-chatbot`
- Visibilité : **Private** (recommandé pour un projet académique en cours)
- **Ne cochez pas** « Add a README », « .gitignore » ni « license » : ces fichiers existent déjà en local.

### 8.2 Initialiser et publier depuis le dossier du projet

```bash
cd <chemin>/narsa-chatbot

git init -b main

# Vérifier qu'aucun fichier sensible n'est inclus AVANT le premier commit
git add .
git status

git commit -m "chore: initialisation de la structure du projet NARSA Chatbot"

git remote add origin https://github.com/<organisation-ou-utilisateur>/narsa-chatbot.git
git push -u origin main

# Créer les branches de travail à partir de main
git checkout -b develop
git push -u origin develop

git checkout -b feature/frontend develop
git push -u origin feature/frontend

git checkout -b feature/backend develop
git push -u origin feature/backend

git checkout -b feature/ai-engine develop
git push -u origin feature/ai-engine

git checkout develop
```

### 8.3 Configurer GitHub

1. **Settings → Collaborators** : inviter l'autre membre (rôle *Write*).
2. **Settings → General → Default branch** : choisir `develop`, pour que les PR ciblent `develop` par défaut.
3. **Settings → Branches → Add branch protection rule** (ou *Rules → Rulesets*), pour `main` et `develop` :
   - ☑ Require a pull request before merging
   - ☑ Require approvals : 1
   - ☑ Do not allow bypassing the above settings *(facultatif)*

> Sur un dépôt **privé** avec un compte GitHub gratuit, la protection de branches peut ne pas
> être disponible. Le compte [GitHub Education](https://education.github.com/) (Pro gratuit pour
> les étudiants) la débloque. À défaut, appliquez les règles par discipline d'équipe.

## 9. Résoudre un conflit

Un conflit survient si les deux membres modifient les mêmes lignes d'un même fichier
(en pratique, un fichier partagé comme `README.md` ou `docs/API_CONTRACT.md`).

```bash
git checkout feature/backend
git pull origin develop
# CONFLICT (content): Merge conflict in docs/API_CONTRACT.md
```

Ouvrir le fichier et choisir le contenu à garder entre les marqueurs :

```text
<<<<<<< HEAD
votre version
=======
version venant de develop
>>>>>>> origin/develop
```

Puis :

```bash
git add docs/API_CONTRACT.md
git commit -m "merge: intègre develop et résout le conflit du contrat d'API"
git push origin feature/backend
```

En cas de doute, annuler la fusion en cours avec `git merge --abort`, puis en discuter
avec l'autre membre.

## 10. Aide-mémoire

| Action | Commande |
|--------|----------|
| État du dépôt | `git status` |
| Branche courante et branches existantes | `git branch -a` |
| Changer de branche | `git checkout <branche>` |
| Récupérer develop dans sa branche | `git pull origin develop` |
| Ajouter des fichiers | `git add <chemin>` |
| Commiter | `git commit -m "type(module): message"` |
| Envoyer | `git push origin <branche>` |
| Historique compact | `git log --oneline --graph --all` |
| Mettre de côté des modifications | `git stash` puis `git stash pop` |
| Annuler les modifications d'un fichier non commité | `git restore <fichier>` |
