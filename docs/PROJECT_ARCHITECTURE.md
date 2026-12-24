# Architecture du projet — NARSA Chatbot

## 1. Vue d'ensemble

Le projet se compose de trois modules indépendants qui communiquent par HTTP :

```text
┌──────────────┐  HTTP/JSON   ┌──────────────┐  HTTP/JSON   ┌────────────────────────┐
│   Frontend   │ ───────────► │   Backend    │ ───────────► │       AI Engine        │
│   (React)    │ ◄─────────── │  (FastAPI)   │ ◄─────────── │ NLP → Recherche → (LLM)│
│   :5173      │              │   :8000      │              │        :8001           │
└──────────────┘              └──────┬───────┘              └───────────┬────────────┘
                                     │ SQL                              │
                              ┌──────┴───────┐                          │
                              │  SQL Server  │                          │
                              │    :14333    │                          │
                              └──────────────┘                          │
                                                         ┌──────────────┴──────────────┐
                                                         │  knowledge/   (dans Git)    │
                                                         │  data/  embeddings/ models/ │
                                                         │      (hors GitHub)          │
                                                         └─────────────────────────────┘
```

Principes :

1. **Séparation stricte des responsabilités.** Chaque module a un propriétaire et un dossier dédié.
2. **Un contrat explicite entre Backend et AI Engine** ([API_CONTRACT.md](API_CONTRACT.md)).
   Tant qu'il est respecté, chaque membre peut faire évoluer son module librement.
3. **Le Backend est l'unique point d'entrée** pour le Frontend. L'AI Engine n'est jamais exposé
   directement au navigateur.
4. **Le code et la base de connaissances rédigée par l'équipe (`ai-engine/knowledge/`) sont
   versionnés ; les documents bruts volumineux, les index et les modèles ne le sont pas.**

## 2. Modules

### 2.1 Frontend — `frontend/` (Membre 1)

| Élément | Rôle |
|---------|------|
| `src/` | Composants React, pages, services d'appel à l'API |
| `public/` | Fichiers statiques (icônes, logo) |
| `package.json` | Dépendances et scripts npm |
| `.env.example` | `VITE_API_URL` : adresse du Backend |

Responsabilités : interface de conversation, affichage des réponses et des sources,
gestion des états (chargement, erreur), trace réelle de chaque réponse (étapes exécutées,
durées mesurées, passages trouvés), avis 👍 / 👎 et signalement d'une réponse incorrecte,
connexion et inscription, page d'administration.

### 2.2 Backend — `backend/` (Membre 1)

| Élément | Rôle |
|---------|------|
| `app/` | Code de l'API : routes, schémas, configuration, client AI Engine |
| `requirements.txt` | Dépendances Python du backend |
| `.env.example` | Port, CORS, URL de l'AI Engine |

Responsabilités : exposer l'API publique, valider les entrées, gérer CORS et erreurs,
relayer les questions vers l'AI Engine, mettre en forme les réponses, relayer la trace de
l'AI Engine, enregistrer les avis, attribuer à chaque requête un identifiant `X-Request-ID`
transmis à l'AI Engine et écrit dans les journaux, gérer les comptes et leurs rôles, enregistrer les
conversations dans SQL Server et calculer les statistiques d'administration.

Organisation de `app/` (détails : [backend/README.md](../backend/README.md#architecture)) :

```text
app/
├── main.py        # création de l'application FastAPI
├── api/           # routes et contrôle des accès
├── controllers/   # cas d'usage
├── services/      # chat, stockage, statistiques
├── clients/       # client HTTP vers l'AI Engine
├── db/            # tables et connexion à SQL Server
├── schemas/       # modèles Pydantic (requêtes / réponses)
└── core/          # configuration, erreurs, mots de passe et jetons
```

Base de données : SQL Server 2022, dans un conteneur Docker dont la création est décrite dans
`database/`. Schéma : [backend/README.md](../backend/README.md#base-de-données).

### 2.3 AI Engine — `ai-engine/` (Membre 2)

| Dossier | Rôle |
|---------|------|
| `knowledge/` | Base de connaissances : fiches Markdown des démarches routières, avec sources et niveaux de preuve — **versionnée** ([README](../ai-engine/knowledge/README.md)) |
| `data/` | Documents sources bruts et traités — **non versionné** |
| `embeddings/` | Index vectoriel FAISS et passages — **artefacts non versionnés** |
| `rag/` | Pipeline : recherche des passages pertinents + génération de la réponse |
| `nlp/` | Prétraitement : nettoyage, normalisation, détection de langue, découpage |
| `models/` | Poids des modèles — **non versionné** |
| `selected/` | Modèle retenu et validé par la CI : index et réglages — **non versionné** ([README](../ai-engine/selected/README.md)) |
| `evaluation/` | Jeux de questions de test, métriques de qualité, RAGAS, suivi des expériences et sélection du modèle avec MLflow |
| `main.py` | Point d'entrée du service |

Pipeline RAG implémenté (détails et choix : [ai-engine/README.md](../ai-engine/README.md)) :

```text
Indexation (au démarrage si une fiche a changé ; dans l'image Docker, à sa construction)
  fiches (knowledge/) → nettoyage du Markdown, passages de 100 mots au plus (nlp/)
           → embeddings multilingual-e5-small, en local (rag/embedder.py) → index FAISS (embeddings/)

Requête (en ligne) — chaque étape est mesurée et ajoutée à la trace
  question → langue (fr/ar/en), salutation ? (nlp/)
           → réécriture pour la recherche : darija traduite, fautes corrigées (nlp/rewrite.py)
           → sujets de la question (téléphone, ceinture, sanctions…) (nlp/intent.py)
           → embedding → 5 passages les plus proches (FAISS), reclassés selon le sujet
           → seuil de score + vocabulaire du domaine + contrôle de pertinence → sinon « rien trouvé »
           → réponse extractive recomposée : réponse directe, lignes du sujet seulement, exemple,
             conseil de prévention sourcé, sources (mode par défaut)
             ou réponse rédigée à partir de ces passages : modèle local qwen3:8b servi par Ollama
             (si OLLAMA_URL est configurée, réglage de Docker Compose), suivie des extraits exacts
             des fiches citées ; ou Claude (si LLM_API_KEY est configurée)
           → réponse + sources + trace (X-Request-ID, étapes, durées, passages)
```

La qualité est mesurée sur trois jeux de questions annotées, avec des métriques maison et RAGAS
([ai-engine/evaluation/README.md](../ai-engine/evaluation/README.md)).

## 3. Indépendance des modules

| Règle | Effet |
|-------|-------|
| Chaque membre modifie uniquement ses dossiers | Pas de conflit Git entre les membres |
| Dépendances séparées par module | Chacun installe uniquement ce dont il a besoin |
| `.env.example` par module | Configuration indépendante |
| Contrat d'API versionné | Le Backend peut simuler (mock) l'AI Engine en attendant son implémentation |

Fichiers partagés (`README.md`, `requirements.txt` racine, `docs/`, `.gitignore`) :
toute modification passe par une Pull Request relue par l'autre membre.

## 4. Gestion des données et des modèles

GitHub n'est pas adapté aux fichiers volumineux (limite de 100 Mo par fichier, dépôt alourdi
définitivement). La stratégie retenue :

| Type | Stockage | Dans Git |
|------|----------|----------|
| Code de traitement / d'indexation | Dépôt GitHub | Oui |
| Base de connaissances (`knowledge/`) : fiches Markdown rédigées par l'équipe (≈ 360 Ko) | Dépôt GitHub | Oui |
| Documents sources (`data/`) | Espace partagé de l'équipe (Google Drive, OneDrive…) | Non |
| Embeddings / index (`embeddings/`) | Régénérés localement à partir du code | Non |
| Modèles (`models/`) | Téléchargés depuis leur source (ex. Hugging Face Hub) ou espace partagé | Non |
| Petits fichiers de test (< 1 Mo, ex. questions d'évaluation) | Dépôt GitHub, dans `evaluation/` | Oui |

Bonnes pratiques :

- Tenir à jour dans `ai-engine/data/README.md` et `ai-engine/models/README.md` la liste des
  fichiers attendus, leur source et leur version.
- Versionner la base de connaissances : c'est du texte léger, écrit par l'équipe, et chaque
  modification d'une règle (montant, délai) doit être relue en Pull Request et tracée.
- Rendre l'indexation **reproductible** : un script doit pouvoir reconstruire `embeddings/`
  à partir de `knowledge/` et de `data/`.
- Si le volume ou le besoin de traçabilité augmente, envisager
  [DVC](https://dvc.org/) ou [Git LFS](https://git-lfs.com/).

## 5. Configuration et secrets

- Chaque module lit sa configuration depuis son propre fichier `.env`. Celui de la racine contient les
  secrets de Docker Compose : mots de passe de SQL Server, clé des connexions, code administrateur.
- Les `.env` sont ignorés par Git ; les `.env.example` documentent les variables attendues,
  sans valeur sensible.
- Toute nouvelle variable doit être ajoutée au `.env.example` correspondant, dans le même commit.

## 6. Du commit au site surveillé (MLOps)

```text
Développeur ──push──► GitHub ──► GitHub Actions
                                  │
   CI   ruff, black, pytest, eslint, vitest ──► SonarCloud (Quality Gate)
   CT   MLflow : 6 réglages comparés, le meilleur est gardé si son F1 suffit
   Test images Docker avec ce modèle ──► tests de fumée ──► JMeter (P95 ≤ 500 ms, erreurs ≤ 1 %)
   CD   sur main : connexion à Azure sans mot de passe (OIDC) ──► déploiement ──► tests de fumée
                                  │
                                  ▼
        Azure App Service : Nginx + Backend + AI Engine ──► Azure SQL
                                  │ GET /api/metrics, toutes les 15 s
                                  ▼
                         Prometheus (3 alertes) ──► Grafana
```

Chaque étape bloque les suivantes : une version qui échoue quelque part n'atteint jamais le site.

| Étape | Où |
|-------|----|
| Pipeline | [.github/workflows/ci.yml](../.github/workflows/ci.yml) |
| Sélection du modèle | [ai-engine/evaluation/select_model.py](../ai-engine/evaluation/select_model.py) |
| Test de performance | [load-tests/](../load-tests/README.md) |
| Déploiement | [deploy/azure/](../deploy/azure/README.md) |
| Surveillance | [monitoring/](../monitoring/README.md) |

« Entraînement » désigne ici le choix du modèle d'embeddings et de son seuil, puis la construction de
l'index : le projet n'entraîne pas de poids, il s'appuie sur des modèles publics déjà entraînés.
