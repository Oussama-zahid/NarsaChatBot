# NARSA Chatbot

Assistant conversationnel intelligent développé dans le cadre d'un projet académique.
Le chatbot répond aux questions des utilisateurs en s'appuyant sur une architecture
**RAG (Retrieval-Augmented Generation)** : les réponses sont générées à partir d'une base
documentaire de référence plutôt qu'à partir des seules connaissances d'un modèle de langage.

> **Statut :** initialisation du projet. La structure, la configuration et la documentation
> sont en place ; les fonctionnalités restent à développer.

---

## Sommaire

- [Architecture](#architecture)
- [Technologies](#technologies)
- [Équipe et responsabilités](#équipe-et-responsabilités)
- [Prérequis](#prérequis)
- [Installation](#installation)
- [Lancement en développement](#lancement-en-développement)
- [Workflow Git](#workflow-git)
- [Sécurité](#sécurité)
- [Documentation](#documentation)

---

## Architecture

```text
narsa-chatbot/
│
├── frontend/                 # Interface utilisateur (React)       — Membre 1
│   ├── src/
│   ├── public/
│   ├── .env.example
│   └── package.json
│
├── backend/                  # API REST (FastAPI)                  — Membre 1
│   ├── app/
│   ├── .env.example
│   └── requirements.txt
│
├── ai-engine/                # Moteur IA (RAG, NLP)                — Membre 2
│   ├── data/                 #   données sources (non versionnées)
│   ├── embeddings/           #   vecteurs / index (non versionnés)
│   ├── rag/                  #   pipeline de recherche + génération
│   ├── nlp/                  #   prétraitement du langage
│   ├── models/               #   poids des modèles (non versionnés)
│   ├── evaluation/           #   mesure de la qualité des réponses
│   ├── .env.example
│   ├── requirements.txt
│   └── main.py
│
├── docs/                     # Documentation du projet
├── .github/                  # Modèle de Pull Request
├── .gitignore
├── .gitattributes
├── README.md
└── requirements.txt          # Agrège les dépendances Python
```

Flux d'une question :

```text
Utilisateur ──► Frontend ──HTTP──► Backend ──HTTP──► AI Engine
                (React)            (FastAPI)          (RAG : recherche + LLM)
                   ◄──────────────────◄──────────────────┘
```

Le Frontend ne communique **jamais** directement avec l'AI Engine : le Backend est
l'unique point d'entrée. Détails dans [docs/PROJECT_ARCHITECTURE.md](docs/PROJECT_ARCHITECTURE.md).

---

## Technologies

| Module    | Technologies |
|-----------|----------------------|
| Frontend  | React 19, Vite, Tailwind CSS, React Router, Axios |
| Backend   | Python 3.10+, FastAPI, Uvicorn, Pydantic, HTTPX |
| AI Engine | Python 3.11, FastAPI, onnxruntime + tokenizers (modèle multilingue multilingual-e5-small), NumPy ; rédaction des réponses facultative : modèle local `qwen3:8b` servi par Ollama (gratuit, sur la machine) ou Claude (SDK `anthropic`, payant) ; sans modèle, passages cités |
| Outils    | Git, GitHub Actions, Docker Compose, pytest, ruff, ESLint, Vitest, SonarCloud |

---

## Équipe et responsabilités

| Membre | Périmètre | Dossiers |
|--------|-----------|----------|
| **Membre 1** | Frontend + Backend : interface, API, routes, intégration du chatbot | `frontend/`, `backend/` |
| **Membre 2** | AI Engine : données, embeddings, RAG, NLP, modèles, évaluation | `ai-engine/` |

Répartition détaillée : [docs/TASK_DISTRIBUTION.md](docs/TASK_DISTRIBUTION.md).

---

## Prérequis

- [Git](https://git-scm.com/) 2.30+
- [Python](https://www.python.org/) 3.10+
- [Node.js](https://nodejs.org/) 18+ (LTS recommandée) et npm

---

## Installation

### 1. Cloner le dépôt

```bash
git clone https://github.com/<organisation-ou-utilisateur>/narsa-chatbot.git
cd narsa-chatbot
git checkout develop
```

### 2. Environnement Python

Créer **un seul** environnement virtuel à la racine (le dossier `.venv/` est ignoré par Git) :

```bash
python -m venv .venv

# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# Linux / macOS
source .venv/bin/activate

# Tout installer…
pip install -r requirements.txt
# …ou seulement son module
pip install -r backend/requirements.txt
pip install -r ai-engine/requirements.txt
```

### 3. Frontend

```bash
cd frontend
npm install
```

### 4. Variables d'environnement

Chaque module fournit un fichier `.env.example`. Copiez-le en `.env` puis complétez-le :

```bash
# Linux / macOS / Git Bash
cp frontend/.env.example  frontend/.env
cp backend/.env.example   backend/.env
cp ai-engine/.env.example ai-engine/.env
```

```powershell
# Windows (PowerShell)
Copy-Item frontend\.env.example  frontend\.env
Copy-Item backend\.env.example   backend\.env
Copy-Item ai-engine\.env.example ai-engine\.env
```

Dans `ai-engine/.env`, rien n'est obligatoire. Pour qu'un modèle de langage rédige les réponses,
renseigner `OLLAMA_URL` (modèle local servi par Ollama, gratuit) ou `LLM_API_KEY` (Claude,
payant) : sans l'un ni l'autre, l'AI Engine cite les passages trouvés (voir
[ai-engine/README.md](ai-engine/README.md#modes-de-réponse)). Docker Compose lit aussi ce fichier.

### 5. Données et modèles

La base de connaissances (fiches des démarches) est versionnée dans `ai-engine/knowledge/`.
Le modèle d'embeddings n'est **pas** stocké sur GitHub : l'AI Engine le télécharge lui-même,
à une version figée, dans `ai-engine/models/` au premier démarrage, puis construit l'index
dans `ai-engine/embeddings/` (voir [docs/PROJECT_ARCHITECTURE.md](docs/PROJECT_ARCHITECTURE.md#gestion-des-données-et-des-modèles)).

---

## Lancement avec Docker (recommandé)

Prérequis : [Docker Desktop](https://www.docker.com/products/docker-desktop/) démarré.

```bash
docker compose up --build -d     # construit et lance les 3 services
docker compose ps                # état : les 3 doivent être « healthy »
docker compose logs -f backend   # journaux d'un service
docker compose down              # arrêt
```

| Service   | URL | Remarque |
|-----------|-----|----------|
| Application | http://localhost:8080 | Nginx sert l'interface et relaie `/api` vers le Backend |
| Backend (Swagger) | http://localhost:8000/docs | accessible depuis cette machine uniquement |
| AI Engine | — | interne au réseau Docker |

La première construction télécharge le modèle d'embeddings (135 Mo) dans l'image de l'AI Engine ;
les suivantes le reprennent du cache Docker. Si [Ollama](https://ollama.com) tourne sur la machine
avec `qwen3:8b` (`ollama pull qwen3:8b`), l'AI Engine l'utilise pour rédiger les réponses ;
sinon il cite les passages trouvés. Détails : [ai-engine/README.md](ai-engine/README.md#modes-de-réponse).

## Lancement en développement (sans Docker)

| Service   | Commande | URL |
|-----------|----------|-----|
| AI Engine | `cd ai-engine` puis `uvicorn main:app --port 8001` | http://localhost:8001 |
| AI Engine simulé (pannes, lenteurs) | `cd backend` puis `python scripts/mock_ai_engine.py` | http://localhost:8001 |
| Backend   | `cd backend` puis `uvicorn app.main:app --reload --port 8000` | http://localhost:8000 |
| Frontend  | `cd frontend` puis `npm run dev` | http://localhost:5173 |

Pour que le Frontend appelle le Backend, `frontend/.env` doit contenir
`VITE_API_BASE_URL=http://localhost:8000/api` et `VITE_USE_MOCK_API=false`.
Détails : [backend/README.md](backend/README.md) et [frontend/README.md](frontend/README.md).

---

## Workflow Git

| Branche | Rôle |
|---------|------|
| `main` | Versions stables uniquement. Pas de commit direct. |
| `develop` | Intégration des fonctionnalités. Cible de toutes les Pull Requests. |
| `feature/frontend` | Travail du Membre 1 sur l'interface |
| `feature/backend` | Travail du Membre 1 sur l'API |
| `feature/ai-engine` | Travail du Membre 2 sur le moteur IA |

Cycle quotidien :

```bash
git checkout feature/ai-engine
git pull origin develop          # récupérer le travail de l'autre membre
# ... développer ...
git add ai-engine/
git commit -m "feat(ai-engine): ajoute le découpage des documents"
git push origin feature/ai-engine
# puis ouvrir une Pull Request vers develop sur GitHub
```

Guide complet : [docs/GIT_WORKFLOW.md](docs/GIT_WORKFLOW.md).

### Intégration continue

Chaque push et chaque Pull Request vers `develop` ou `main` lance
[.github/workflows/ci.yml](.github/workflows/ci.yml) (onglet **Actions** de GitHub) :

| Job | Vérifie |
|-----|---------|
| Backend | `ruff check`, `ruff format --check`, pytest avec couverture minimale de 90 % |
| Frontend | eslint, vitest, build de production |
| SonarCloud | analyse de qualité et Quality Gate ([sonar-project.properties](sonar-project.properties)), sur les Pull Requests et sur `develop` uniquement (limite du plan gratuit) |
| Intégration | construction des images, `docker compose up`, tests de fumée à travers Nginx |

**Une Pull Request n'est fusionnée que si tous les jobs sont verts.**

---

## Sécurité

- Les fichiers `.env` ne sont **jamais** versionnés ; seuls les `.env.example` le sont.
- Aucun mot de passe, token ou clé API ne doit apparaître dans le code ou dans un commit.
- Les environnements virtuels, `node_modules/`, caches et fichiers temporaires sont ignorés.
- Les datasets, embeddings et modèles lourds restent hors de GitHub.

Si un secret a été poussé par erreur : **révoquez-le immédiatement** auprès du fournisseur,
puis prévenez l'autre membre. Le supprimer dans un nouveau commit ne suffit pas, car il reste
présent dans l'historique Git.

---

## Documentation

| Document | Contenu |
|----------|---------|
| [docs/PROJECT_ARCHITECTURE.md](docs/PROJECT_ARCHITECTURE.md) | Architecture générale, modules, gestion des données |
| [docs/GIT_WORKFLOW.md](docs/GIT_WORKFLOW.md) | Guide de collaboration Git et GitHub |
| [docs/TASK_DISTRIBUTION.md](docs/TASK_DISTRIBUTION.md) | Répartition des responsabilités |
| [docs/API_CONTRACT.md](docs/API_CONTRACT.md) | Contrat d'échange Backend ↔ AI Engine |
