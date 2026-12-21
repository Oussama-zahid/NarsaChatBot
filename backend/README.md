# NARSA Chatbot — Backend

API REST (FastAPI) entre le Frontend React et l'AI Engine. Le Backend valide les
requêtes, relaie les questions à l'AI Engine selon [docs/API_CONTRACT.md](../docs/API_CONTRACT.md),
met en forme les réponses et traduit toutes les pannes en erreurs compréhensibles.
Il ne fait **aucun** traitement d'IA (pas de RAG, pas de NLP).

```text
Frontend :5173 ──► Backend :8000 /api ──► AI Engine :8001 /v1
```

## Installation

Depuis la racine du dépôt (un seul environnement virtuel, voir le README principal) :

```bash
python -m venv .venv
.venv\Scripts\Activate.ps1          # Windows PowerShell — Linux/macOS : source .venv/bin/activate
pip install -r requirements.txt     # backend + ai-engine + pytest/ruff
# ou seulement le Backend et ses outils (mêmes versions que la CI) :
#   pip install -r backend/requirements-dev.txt

cp backend/.env.example backend/.env   # PowerShell : Copy-Item backend\.env.example backend\.env
```

## Lancement

```bash
cd backend
uvicorn app.main:app --reload --port 8000
```

- Documentation interactive (Swagger) : http://localhost:8000/docs
- Sans AI Engine démarré, le Backend fonctionne : `/api/chat/health` indique `ai_engine: down`
  et `/api/chat/message` renvoie `503 AI_ENGINE_UNAVAILABLE`.

### AI Engine simulé (en attendant le vrai service)

```bash
cd backend
python scripts/mock_ai_engine.py      # http://localhost:8001, conforme au contrat v1.3
```

Mots-clés dans la question : `#lent` (timeout), `#erreur` (500), `#pasprêt` (503), `#invalide` (JSON invalide).
Le faux AI Engine ne renvoie pas de `trace` : il n'exécute aucune recherche, le Frontend
n'affiche donc aucune étape.

### Avec le Frontend

Dans `frontend/.env` (fichier local, non versionné) :

```bash
VITE_API_BASE_URL=http://localhost:8000/api
VITE_USE_MOCK_API=false
```

## Tests

```bash
cd backend
pytest              # tous les tests (aucun réseau : l'AI Engine est simulé par httpx.MockTransport)
pytest -v -k health # un sous-ensemble
ruff check .        # analyse statique
```

## Endpoints

| Méthode | Chemin | Rôle |
|---------|--------|------|
| POST | `/api/chat/message` | Envoie une question à l'AI Engine, renvoie sa réponse |
| GET | `/api/chat/health` | État du Backend et de l'AI Engine (toujours `200`) |
| GET | `/api/conversations` | Liste des conversations (plus récente d'abord) |
| POST | `/api/conversations` | Crée une conversation `{ "title"? }` → `201` |
| GET | `/api/conversations/{id}/messages` | Messages d'une conversation |
| DELETE | `/api/conversations/{id}` | Supprime une conversation → `204` |
| PUT | `/api/conversations/{id}/messages/{message_id}/feedback` | Avis sur une réponse de l'assistant : `{ "rating": "up" \| "down" \| null, "reported": bool, "comment"?: string ≤ 1000 }` → message à jour |

Les conversations, et les avis portés sur les réponses, sont stockés **en mémoire** : ils
disparaissent au redémarrage. Chaque avis est aussi écrit dans le journal (voir Traçabilité).

## Traçabilité

- **Identifiant de requête** : chaque requête reçoit un identifiant, repris de l'en-tête
  `X-Request-ID` s'il est fourni (1 à 64 caractères `A-Z a-z 0-9 _ -`), créé sinon. Il est
  transmis à l'AI Engine dans le même en-tête, renvoyé au navigateur (en-tête et
  `metadata.request_id`) et écrit dans le journal : une question se suit ainsi du Frontend
  jusqu'à l'AI Engine.
- **Trace** : le Backend relaie telle quelle la `trace` de l'AI Engine (étapes réellement
  exécutées, durées mesurées, passages trouvés ; voir le contrat, section 2.2) dans
  `message.trace`. Elle est conservée avec le message : elle reste visible dans l'historique.
- **Journal** : une ligne JSON par requête (`event: "http_request"` : identifiant, méthode,
  chemin, statut, durée) et une par avis (`event: "feedback"` : note, signalement, commentaire
  tronqué à 500 caractères, et `answer_request_id`, l'identifiant de la question qui a produit la
  réponse évaluée).

### Exemple

```bash
curl -X POST http://localhost:8000/api/chat/message \
  -H "Content-Type: application/json" \
  -d '{"message": "Comment obtenir le permis ?", "conversation_id": null, "history": []}'
```

```json
{
  "conversation_id": "conv_f7853beeac2d4491",
  "message": {
    "id": "msg_45bf…", "role": "assistant", "content": "…", "created_at": "2026-11-18T23:42:49Z",
    "sources": [{ "title": "guide.pdf", "url": null, "excerpt": "…", "score": 0.9 }],
    "trace": { "request_id": "9c1e…", "outcome": "answered", "steps": ["…"], "total_ms": 14.2, "…": "…" },
    "feedback": null
  },
  "user_message": { "id": "msg_6e6c…", "role": "user", "content": "Comment obtenir le permis ?", "…": "…" },
  "conversation": { "id": "conv_f785…", "title": "Comment obtenir le permis ?", "created_at": "…", "updated_at": "…" },
  "metadata": { "language": "fr", "confidence": 0.82, "processing_time_ms": 1240, "request_id": "9c1e…" }
}
```

## Erreurs

Format unique : `{ "error": { "code": "...", "message": "..." } }` (+ `details` pour la validation).

| HTTP | `code` | Cas |
|------|--------|-----|
| 400 | `INVALID_REQUEST` | Corps illisible (ex. encodage non UTF-8) |
| 404 | `CONVERSATION_NOT_FOUND` / `MESSAGE_NOT_FOUND` / `NOT_FOUND` | Conversation / message / route inconnus |
| 422 | `VALIDATION_ERROR` | Message vide ou > 2000 caractères, champ invalide, JSON mal formé |
| 422 | `FEEDBACK_NOT_ALLOWED` | Avis sur un message qui n'est pas une réponse de l'assistant |
| 502 | `AI_ENGINE_ERROR` | L'AI Engine a répondu une erreur (4xx/5xx hors 503) |
| 502 | `AI_ENGINE_INVALID_RESPONSE` | Réponse AI illisible ou non conforme au contrat |
| 503 | `AI_ENGINE_UNAVAILABLE` | AI Engine injoignable ou pas prêt (`503 NOT_READY`) |
| 504 | `AI_ENGINE_TIMEOUT` | Pas de réponse dans le délai `AI_ENGINE_TIMEOUT` |
| 500 | `INTERNAL_ERROR` | Erreur inattendue du Backend |

Les messages sont génériques ; le détail technique est uniquement journalisé côté serveur.

## Configuration (`backend/.env`)

| Variable | Défaut | Rôle |
|----------|--------|------|
| `APP_ENV` | `development` | Environnement |
| `APP_PORT` | `8000` | Port documenté (passé à uvicorn avec `--port`) |
| `LOG_LEVEL` | `INFO` | Niveau de journalisation |
| `CORS_ORIGINS` | `http://localhost:5173` | Origines autorisées, séparées par des virgules |
| `AI_ENGINE_URL` | `http://localhost:8001` | URL de l'AI Engine |
| `AI_ENGINE_TIMEOUT` | `25` | Délai max d'une réponse AI (s) — inférieur aux 30 s du Frontend |
| `AI_ENGINE_HEALTH_TIMEOUT` | `3` | Délai max du contrôle de santé (s) |
| `CHAT_HISTORY_MAX` | `10` | Messages d'historique transmis à l'AI Engine |

## Architecture

```text
app/
├── main.py                      création de l'app, CORS, handlers, X-Request-ID, cycle de vie du client HTTP
├── core/config.py               configuration (pydantic-settings)
├── core/exceptions.py           exceptions métier → format d'erreur commun
├── api/dependencies.py          injection des controllers / client AI
├── api/routes/                  chat.py, conversations.py : HTTP uniquement
├── controllers/                 orchestration d'un cas d'usage
├── services/chat_service.py     traduction Frontend ↔ contrat AI
├── services/conversation_store.py  stockage en mémoire (conversations, messages, avis)
├── clients/ai_engine_client.py  seul module qui appelle l'AI Engine
└── schemas/                     validation Pydantic (Frontend et contrat AI)
```

Chaque couche n'utilise que celle du dessous : routes → controllers → services → client AI.
