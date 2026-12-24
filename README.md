# NARSA Chatbot

Assistant conversationnel intelligent développé dans le cadre d'un projet académique.
Le chatbot répond aux questions des utilisateurs en s'appuyant sur une architecture
**RAG (Retrieval-Augmented Generation)** : les réponses sont générées à partir d'une base
documentaire de référence plutôt qu'à partir des seules connaissances d'un modèle de langage.

> **Statut :** fonctionnel de bout en bout. Comptes citoyen et administrateur, chat en français, en
> arabe et en darija avec sources citées, avis sur les réponses, page d'administration, base SQL Server.

---

## Sommaire

- [Architecture](#architecture)
- [Technologies](#technologies)
- [Équipe et responsabilités](#équipe-et-responsabilités)
- [Prérequis](#prérequis)
- [Installation](#installation)
- [Lancement en développement](#lancement-en-développement-sans-docker)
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
│   ├── selected/             #   modèle validé par la CI (non versionné)
│   ├── evaluation/           #   mesure de la qualité des réponses
│   ├── .env.example
│   ├── requirements.txt
│   └── main.py
│
├── database/                 # Création de la base SQL Server (conteneur Docker)
├── load-tests/               # Tests de performance JMeter et k6
├── deploy/                   # Déploiement sur Azure App Service
├── monitoring/               # Surveillance du site : Prometheus et Grafana
├── docs/                     # Documentation du projet
├── .github/                  # Pipeline CI/CD et modèle de Pull Request
├── .gitignore
├── .gitattributes
├── .env.example              # Secrets et réglages de Docker Compose
├── docker-compose.yml        # Lance les 4 services
├── README.md
└── requirements.txt          # Agrège les dépendances Python
```

Flux d'une question :

```text
Utilisateur ──► Frontend ──HTTP──► Backend ──HTTP──► AI Engine
                (React)            (FastAPI)          (RAG : recherche + LLM)
                   ◄──────────────────◄──────────────────┘
                                       │
                                       └──► SQL Server : comptes, conversations, avis
```

Le Frontend ne communique **jamais** directement avec l'AI Engine : le Backend est
l'unique point d'entrée. Détails dans [docs/PROJECT_ARCHITECTURE.md](docs/PROJECT_ARCHITECTURE.md).

---

## Technologies

| Module    | Technologies |
|-----------|----------------------|
| Frontend  | React 19, Vite, Tailwind CSS, React Router, Axios |
| Backend   | Python 3.11+, FastAPI, Uvicorn, Pydantic, HTTPX, SQLAlchemy, PyJWT |
| Base de données | SQL Server 2022 (Docker), consultable avec SQL Server Management Studio |
| AI Engine | Python 3.11, FastAPI, onnxruntime + tokenizers (modèle multilingue multilingual-e5-small), FAISS ; rédaction des réponses facultative : modèle local `qwen3:8b` servi par Ollama (gratuit, sur la machine) ou Claude (SDK `anthropic`, payant) ; sans modèle, passages cités |
| Qualité et évaluation | pytest, Vitest, ruff, black, ESLint, SonarCloud, RAGAS, MLflow, JMeter, k6 |
| Livraison | Git, GitHub Actions, Docker Compose, GitHub Container Registry, Azure App Service et Azure SQL |
| Surveillance | Prometheus, Grafana |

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
- [Python](https://www.python.org/) 3.11+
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
dans `ai-engine/embeddings/` (voir [docs/PROJECT_ARCHITECTURE.md](docs/PROJECT_ARCHITECTURE.md#4-gestion-des-données-et-des-modèles)).

---

## Lancement avec Docker (recommandé)

Prérequis : [Docker Desktop](https://www.docker.com/products/docker-desktop/) démarré.

La première fois, créer le fichier `.env` à la racine et y remplacer les valeurs `à-changer`
(mots de passe de SQL Server, clé des connexions, code administrateur) :

```bash
cp .env.example .env             # PowerShell : Copy-Item .env.example .env
```

```bash
docker compose up --build -d     # construit et lance les 4 services
docker compose ps                # état : les 4 doivent être « healthy »
docker compose logs -f backend   # journaux d'un service
docker compose down              # arrêt ; les données de SQL Server sont conservées
```

| Service   | URL | Remarque |
|-----------|-----|----------|
| Application | http://localhost:8080 | Nginx sert l'interface et relaie `/api` vers le Backend |
| Backend (Swagger) | http://localhost:8000/docs | accessible depuis cette machine uniquement |
| Métriques | http://localhost:8080/api/metrics | format Prometheus ; des totaux seulement, aucune question ni aucun compte |
| AI Engine | — | interne au réseau Docker |
| SQL Server | `localhost,14333` | accessible depuis cette machine uniquement (voir ci-dessous) |

La première construction télécharge le modèle d'embeddings (135 Mo) dans l'image de l'AI Engine ;
les suivantes le reprennent du cache Docker. Si [Ollama](https://ollama.com) tourne sur la machine
avec `qwen3:8b` (`ollama pull qwen3:8b`), l'AI Engine l'utilise pour rédiger les réponses ;
sinon il cite les passages trouvés. Détails : [ai-engine/README.md](ai-engine/README.md#modes-de-réponse).

### Évaluation et tests de performance

Ces outils ne démarrent pas avec `docker compose up` ; ils ont leurs propres commandes :

| Outil | Commande | Résultats |
|---|---|---|
| RAGAS | `docker compose --profile evaluation run --rm evaluation python -m evaluation.ragas_eval` | [ai-engine/evaluation/README.md](ai-engine/evaluation/README.md#métriques-ragas) |
| MLflow | `docker compose --profile evaluation run --rm evaluation python -m evaluation.track reference`, puis http://localhost:5000 | [ai-engine/evaluation/README.md](ai-engine/evaluation/README.md#suivi-des-expériences-avec-mlflow) |
| Sélection du modèle | `docker compose --profile evaluation run --rm evaluation python -m evaluation.select_model` | [ai-engine/evaluation/README.md](ai-engine/evaluation/README.md#sélection-du-modèle-ct) |
| JMeter | `jmeter -n -t load-tests/chatbot.jmx -l results.jtl` | [load-tests/README.md](load-tests/README.md) |
| k6 | `docker compose --profile load run --rm k6` | [load-tests/README.md](load-tests/README.md#k6) |

### Comptes

L'application s'ouvre sur la page de connexion. « Créer un compte » propose deux types :

- **Citoyen** : pose des questions et ne voit que ses propres conversations.
- **Administrateur** : exige le code `ADMIN_SIGNUP_CODE` du fichier `.env`. Il ouvre en plus la page
  `/admin` : questions posées et réponses données, statistiques, satisfaction, comptes, état des services.

### Consulter la base avec SQL Server Management Studio

1. Nom du serveur : `localhost,14333` (avec une **virgule**).
2. Authentification : **SQL Server**, identifiant `sa`, mot de passe `MSSQL_SA_PASSWORD` du fichier `.env`.
3. Cocher **Certificat de serveur de confiance**, puis se connecter.
4. Ouvrir *Bases de données › NarsaChatbot › Tables* : `users`, `conversations`, `exchanges`
   (une question et sa réponse par ligne) et `feedbacks`.

Ce serveur est indépendant des SQL Server déjà installés sur la machine. Pour effacer toutes ses
données : `docker compose down --volumes`.

## Lancement en développement (sans Docker)

SQL Server reste dans Docker (`docker compose up -d sqlserver`) ; `backend/.env` doit reprendre
`DB_PASSWORD` du fichier `.env` de la racine.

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

### Intégration et déploiement continus

Chaque push et chaque Pull Request vers `develop` ou `main` lance
[.github/workflows/ci.yml](.github/workflows/ci.yml) (onglet **Actions** de GitHub) :

| Job | Vérifie |
|-----|---------|
| Backend, AI Engine | `ruff check`, `black --check`, pytest avec couverture minimale de 90 % |
| Frontend | eslint, vitest, build de production |
| SonarCloud | analyse de qualité et Quality Gate ([sonar-project.properties](sonar-project.properties)), sur les Pull Requests et sur `develop` uniquement (limite du plan gratuit) |
| Modèle | compare les modèles de recherche dans MLflow, garde le meilleur et s'arrête s'il n'atteint pas le F1 minimal ([select_model.py](ai-engine/evaluation/select_model.py)) |
| Intégration | construction des images avec le modèle validé, `docker compose up` avec un vrai SQL Server, tests de fumée à travers Nginx, test JMeter (20 utilisateurs, P95 de 500 ms et 1 % d'erreurs au plus) |
| Déploiement | sur `main` seulement : installe sur Azure les images qui viennent d'être testées, puis vérifie le site ([deploy/azure/README.md](deploy/azure/README.md)) |

Les jobs se suivent dans cet ordre : un échec arrête les suivants, donc rien n'est déployé. Le modèle, le suivi MLflow et le
rapport JMeter se téléchargent en bas de la page de chaque exécution (**Artifacts**).

**Une Pull Request n'est fusionnée que si tous les jobs sont verts.**

---

## Sécurité

- Les fichiers `.env` ne sont **jamais** versionnés ; seuls les `.env.example` le sont.
- Aucun mot de passe, token ou clé API ne doit apparaître dans le code ou dans un commit.
- Les mots de passe des comptes ne sont jamais enregistrés : seule leur empreinte (scrypt, salée) l'est.
- Le Backend contrôle le compte et le rôle à chaque requête ; il se connecte à SQL Server avec un
  compte limité à sa base, jamais avec `sa`.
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
| [deploy/azure/README.md](deploy/azure/README.md) | Installation et déploiement sur Azure, coût, retour en arrière |
| [monitoring/README.md](monitoring/README.md) | Prometheus, tableau de bord Grafana et alertes |
