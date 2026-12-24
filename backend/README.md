# NARSA Chatbot — Backend

API REST (FastAPI) entre le Frontend React et l'AI Engine. Le Backend valide les
requêtes, relaie les questions à l'AI Engine selon [docs/API_CONTRACT.md](../docs/API_CONTRACT.md),
met en forme les réponses et traduit toutes les pannes en erreurs compréhensibles. Il gère aussi les
comptes, enregistre les conversations dans SQL Server et fournit les données de la page
d'administration. Il ne fait **aucun** traitement d'IA (pas de RAG, pas de NLP).

```text
Frontend :5173 ──► Backend :8000 /api ──► AI Engine :8001 /v1
                          └─────────────► SQL Server :14333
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

Le Backend a besoin de sa base : sans elle, il refuse de démarrer. Depuis la racine du dépôt,
`docker compose up -d sqlserver` la lance (voir le README principal pour le fichier `.env`). Reporter
ensuite `DB_PASSWORD` dans `backend/.env`.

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
pytest              # tous les tests, sans réseau : AI Engine simulé, base SQLite en mémoire
pytest -v -k health # un sous-ensemble
ruff check .        # analyse statique
black --check .     # mise en forme (« black . » pour corriger)
```

## Endpoints

Toutes les routes exigent l'en-tête `Authorization: Bearer <jeton>`, sauf l'inscription, la connexion,
l'état des services et les métriques. Dans Swagger, coller le jeton avec le bouton **Authorize**.

| Méthode | Chemin | Rôle |
|---------|--------|------|
| POST | `/api/auth/register` | Crée un compte `{ "full_name", "email", "password", "role": "citizen" \| "admin", "admin_code"? }` → `201` avec le jeton |
| POST | `/api/auth/login` | Connexion `{ "email", "password" }` → `{ "access_token", "expires_at", "user" }` |
| GET | `/api/auth/me` | Compte connecté |
| POST | `/api/chat/message` | Envoie une question à l'AI Engine, renvoie sa réponse |
| GET | `/api/chat/health` | État du Backend, de l'AI Engine et de la base (toujours `200`, sans connexion) |
| GET | `/api/metrics` | Métriques Prometheus, sans connexion : requêtes, temps de réponse, questions par résultat (`narsa_questions_total`), version en service (`narsa_build_info`), mémoire ([metrics.py](app/core/metrics.py)) |
| GET | `/api/conversations` | Conversations du compte connecté (plus récente d'abord) |
| POST | `/api/conversations` | Crée une conversation `{ "title"? }` → `201` |
| GET | `/api/conversations/{id}/messages` | Messages d'une conversation |
| DELETE | `/api/conversations/{id}` | Supprime une conversation → `204` |
| PUT | `/api/conversations/{id}/messages/{message_id}/feedback` | Avis sur une réponse de l'assistant : `{ "rating": "up" \| "down" \| null, "reported": bool, "comment"?: string ≤ 1000 }` → message à jour |
| GET | `/api/admin/overview?days=30` | Statistiques de la période (administrateurs) |
| GET | `/api/admin/questions` | Questions de tous les comptes ; filtres `search`, `outcome`, `rating`, `reported`, `page` (administrateurs) |
| GET | `/api/admin/users` | Comptes inscrits ; `search`, `page` (administrateurs) |

## Comptes et rôles

- **Citoyen** : ne voit que ses conversations. Celle d'un autre compte répond `404`, comme si elle
  n'existait pas.
- **Administrateur** : l'inscription exige `ADMIN_SIGNUP_CODE`. Sans code configuré, aucune inscription
  d'administrateur n'est acceptée.
- Le mot de passe (8 à 128 caractères) n'est jamais enregistré : seule son empreinte scrypt l'est.
- Le jeton (JWT) dure 8 heures et ne contient que l'identifiant du compte : le rôle est relu en base à
  chaque requête.
- Cinq échecs en cinq minutes bloquent les essais (par adresse pour la connexion, pour tous à la
  fois pour le code administrateur).

## Base de données

SQL Server 2022, base `NarsaChatbot`. Les tables sont définies dans
[app/db/models.py](app/db/models.py) et créées au démarrage si elles n'existent pas :

```text
users ──< conversations ──< exchanges ──○ feedbacks
```

- `exchanges` : une question **et** sa réponse par ligne, avec l'issue (`answered`, `not_found`,
  `off_topic`, `small_talk`), la fiche citée en premier, la langue, le modèle et la durée.
- Tous les textes sont en `NVARCHAR` (l'arabe est conservé), toutes les dates en UTC.
- Supprimer une conversation efface réellement ses échanges et ses avis : ils quittent aussi les
  statistiques.
- Une table existante n'est jamais modifiée : après un changement de `models.py`, adapter la base à la
  main ou, en développement, la recréer (`docker compose down --volumes`, qui efface tout).

Chaque avis est aussi écrit dans le journal (voir Traçabilité).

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
  -H "Content-Type: application/json" -H "Authorization: Bearer $TOKEN" \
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
| 401 | `NOT_AUTHENTICATED` / `INVALID_CREDENTIALS` | Jeton absent ou expiré / mauvais identifiants |
| 403 | `FORBIDDEN` / `INVALID_ADMIN_CODE` | Page réservée aux administrateurs / mauvais code |
| 409 | `EMAIL_ALREADY_USED` | Adresse e-mail déjà inscrite |
| 429 | `TOO_MANY_ATTEMPTS` | Trop d'essais de mot de passe ou de code |
| 404 | `CONVERSATION_NOT_FOUND` / `MESSAGE_NOT_FOUND` / `NOT_FOUND` | Conversation / message / route inconnus |
| 422 | `VALIDATION_ERROR` | Message vide ou > 2000 caractères, champ invalide, JSON mal formé |
| 422 | `FEEDBACK_NOT_ALLOWED` | Avis sur un message qui n'est pas une réponse de l'assistant |
| 502 | `AI_ENGINE_ERROR` | L'AI Engine a répondu une erreur (4xx/5xx hors 503) |
| 502 | `AI_ENGINE_INVALID_RESPONSE` | Réponse AI illisible ou non conforme au contrat |
| 503 | `AI_ENGINE_UNAVAILABLE` | AI Engine injoignable ou pas prêt (`503 NOT_READY`) |
| 503 | `DATABASE_UNAVAILABLE` | SQL Server injoignable |
| 504 | `AI_ENGINE_TIMEOUT` | Pas de réponse dans le délai `AI_ENGINE_TIMEOUT` |
| 500 | `INTERNAL_ERROR` | Erreur inattendue du Backend |

Les messages sont génériques ; le détail technique est uniquement journalisé côté serveur.

## Configuration (`backend/.env`)

| Variable | Défaut | Rôle |
|----------|--------|------|
| `APP_ENV` | `development` | Environnement |
| `APP_PORT` | `8000` | Port documenté (passé à uvicorn avec `--port`) |
| `LOG_LEVEL` | `INFO` | Niveau de journalisation |
| `APP_REVISION` | `local` | Commit dont l'image est issue, inscrit à la construction (argument `REVISION`) |
| `CORS_ORIGINS` | `http://localhost:5173` | Origines autorisées, séparées par des virgules |
| `AI_ENGINE_URL` | `http://localhost:8001` | URL de l'AI Engine |
| `AI_ENGINE_TIMEOUT` | `25` | Délai max d'une réponse AI (s) — inférieur aux 30 s du Frontend |
| `AI_ENGINE_HEALTH_TIMEOUT` | `3` | Délai max du contrôle de santé (s) |
| `CHAT_HISTORY_MAX` | `10` | Messages d'historique transmis à l'AI Engine |
| `DB_HOST`, `DB_PORT` | `localhost`, `14333` | Adresse de SQL Server |
| `DB_NAME`, `DB_USER` | `NarsaChatbot`, `narsa_app` | Base et compte (limité à cette base) |
| `DB_PASSWORD` | vide | Mot de passe de ce compte |
| `DATABASE_URL` | vide | Remplace les cinq réglages précédents (URL SQLAlchemy) ; utilisé par les tests |
| `JWT_SECRET` | aléatoire | Clé de signature des jetons, 32 caractères au moins. Absente : tout le monde est déconnecté à chaque redémarrage |
| `JWT_LIFETIME_HOURS` | `8` | Durée d'une connexion |
| `ADMIN_SIGNUP_CODE` | vide | Code exigé à l'inscription d'un administrateur |

## Architecture

```text
app/
├── main.py                      création de l'app, CORS, handlers, X-Request-ID, cycle de vie du client HTTP
├── core/config.py               configuration (pydantic-settings)
├── core/exceptions.py           exceptions métier → format d'erreur commun
├── core/security.py             empreinte des mots de passe, jetons JWT
├── db/                          tables (models.py) et connexion à SQL Server (engine.py)
├── api/dependencies.py          injection des controllers, compte connecté, contrôle du rôle
├── api/routes/                  auth.py, chat.py, conversations.py, admin.py : HTTP uniquement
├── controllers/                 orchestration d'un cas d'usage
├── services/chat_service.py     traduction Frontend ↔ contrat AI
├── services/conversation_store.py  conversations, messages et avis en base
├── services/user_store.py       comptes en base
├── services/statistics.py       lectures de la page d'administration
├── services/attempt_limiter.py  frein aux essais de mots de passe et de codes
├── clients/ai_engine_client.py  seul module qui appelle l'AI Engine
└── schemas/                     validation Pydantic (Frontend et contrat AI)
```

Chaque couche n'utilise que celle du dessous : routes → controllers → services → client AI et base.
