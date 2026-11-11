# Répartition des responsabilités — NARSA Chatbot

## 1. Vue d'ensemble

| | Membre 1 | Membre 2 |
|---|---|---|
| **Rôle** | Développeur Frontend + Backend | Développeur AI Engine |
| **Dossiers** | `frontend/`, `backend/` | `ai-engine/` |
| **Branches** | `feature/frontend`, `feature/backend` | `feature/ai-engine` |
| **Fichiers d'environnement** | `frontend/.env`, `backend/.env` | `ai-engine/.env` |

## 2. Membre 1 — Frontend + Backend

### Frontend (`frontend/`)
- Concevoir et développer l'interface utilisateur du chatbot.
- Gérer l'historique de la conversation côté client.
- Afficher les réponses, les sources et les états (chargement, erreur).
- Appeler l'API Backend via `VITE_API_URL`.

### Backend (`backend/`)
- Développer l'API REST exposée au Frontend.
- Définir et gérer les routes API.
- Valider les requêtes et formater les réponses.
- Implémenter le client HTTP vers l'AI Engine, conforme à [API_CONTRACT.md](API_CONTRACT.md).
- Gérer CORS, délais d'attente et erreurs de l'AI Engine.
- Intégrer le chatbot de bout en bout dans l'application.

## 3. Membre 2 — AI Engine

| Dossier | Tâches |
|---------|--------|
| `data/` | Collecter, nettoyer et organiser les données sources |
| `nlp/` | Prétraitement : normalisation, détection de langue, découpage en passages |
| `embeddings/` | Choisir le modèle d'embeddings, générer et indexer les vecteurs |
| `rag/` | Implémenter la recherche et la génération de réponses |
| `models/` | Sélectionner, télécharger et documenter les modèles IA |
| `evaluation/` | Constituer un jeu de questions de test, mesurer la qualité des réponses |
| `main.py` | Exposer le moteur sous forme de service conforme à [API_CONTRACT.md](API_CONTRACT.md) |

## 4. Responsabilités partagées

| Sujet | Règle |
|-------|-------|
| [API_CONTRACT.md](API_CONTRACT.md) | Toute modification est validée par **les deux** membres |
| `README.md`, `docs/`, `.gitignore`, `requirements.txt` racine | Modification par Pull Request relue par l'autre membre |
| Fusion `develop` → `main` | Décidée ensemble, après test de l'intégration complète |
| Relecture | Chaque Pull Request est relue par l'autre membre avant fusion |

## 5. Points de synchronisation

1. **Validation du contrat d'API** (v0.1 → v1.0) — avant tout développement d'intégration.
2. **Intégration mock** — le Backend fonctionne avec une réponse simulée de l'AI Engine.
3. **Première intégration réelle** — Frontend → Backend → AI Engine de bout en bout.
4. **Évaluation** — revue commune des résultats de `evaluation/`.
5. **Release** — fusion `develop` → `main` et création d'un tag de version.

## 6. Suivi des tâches

Recommandation : utiliser les **GitHub Issues** avec les labels `frontend`, `backend`,
`ai-engine`, `docs`, `bug`, `enhancement`, et un **GitHub Project** (tableau Kanban :
*À faire / En cours / En revue / Terminé*). Lier chaque Pull Request à son issue en écrivant
`Closes #12` dans sa description.
