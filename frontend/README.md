# NARSA Chatbot — Frontend

Interface web du chatbot : React 19, Vite, Tailwind CSS v4, React Router, Axios et Lucide.

## Démarrage rapide

```bash
cd frontend
npm install
cp .env.example .env        # Windows PowerShell : Copy-Item .env.example .env
npm run dev                 # http://localhost:5173
```

Par défaut, l'application fonctionne en **mode démo** : aucun Backend n'est nécessaire.

| Script | Rôle |
|--------|------|
| `npm run dev` | Serveur de développement |
| `npm run build` | Build de production dans `dist/` |
| `npm run preview` | Sert le build de production localement |
| `npm run lint` | Analyse ESLint |
| `npm test` | Tests unitaires (Vitest) |

## Variables d'environnement

| Variable | Défaut | Description |
|----------|--------|-------------|
| `VITE_API_BASE_URL` | `http://localhost:5000/api` | URL de base de l'API Backend |
| `VITE_USE_MOCK_API` | `true` en dev, `false` en prod | `true` : données simulées · `false` : véritables API REST |
| `VITE_API_TIMEOUT_MS` | `30000` | Délai maximal d'une requête |

Dans l'image Docker, Nginx relaie `/api` vers `BACKEND_URL` (`http://backend:8000` par défaut), lue au
démarrage du conteneur.

Toutes les variables `VITE_*` sont visibles dans le navigateur : **n'y placez jamais de secret**.

## Architecture

```text
src/
├── components/
│   ├── layout/      MainLayout, Sidebar, ConversationItem, Header
│   ├── chat/        ChatWindow, ChatInput, MessageList, MessageBubble, TypingIndicator,
│   │                SuggestedQuestions, WelcomeScreen, MarkdownContent, SourceList, CopyButton,
│   │                AnswerTrace (trace réelle de la réponse), FeedbackBar (👍 / 👎, signalement)
│   ├── auth/        guards (accès aux pages), Field (champ de formulaire)
│   ├── admin/       AdminLayout, cartes, graphiques et listes de l'administration
│   └── common/      Button, Loader, ErrorMessage, ConfirmDialog, Brand, ModeBadge
├── pages/           AuthPage (/connexion, /inscription), ChatPage (/ et /c/:conversationId),
│                    admin/ (/admin, /admin/questions, /admin/comptes), NotFoundPage (*)
├── context/         ChatContext (état global du chat), ToastContext (notifications)
├── hooks/           useSession, useRemoteData, useListFilters, useChat, useTranslation, useToast, useMediaQuery, useCopyToClipboard…
├── services/
│   ├── api.js                 client Axios unique : jeton joint, erreurs normalisées
│   ├── session.js             compte connecté et jeton (localStorage)
│   ├── authService.js, adminService.js  façades : choisissent HTTP ou mock
│   ├── endpoints.js           tous les chemins d'URL
│   ├── errors.js              ApiError (codes d'erreur communs)
│   ├── chatService.js         façade : choisit HTTP ou mock
│   ├── conversationService.js façade : choisit HTTP ou mock
│   ├── http/                  implémentation RÉELLE + mappers JSON ↔ interface
│   └── mock/                  implémentation SIMULÉE (aucun lien avec http/)
├── i18n/            textes de l'interface (fr) — prêt pour l'arabe (RTL)
├── config/env.js    lecture centralisée des variables d'environnement
└── utils/           dates, URL sûres, stockage local…
```

Flux d'un message : `ChatInput` → `ChatWindow` → `useChat().sendMessage` (`ChatContext`)
→ `chatService` → `http/chatApi` **ou** `mock/mockChatApi`.

Les composants ne connaissent jamais le mode utilisé : ils appellent uniquement les services.

## Intégration avec le Backend

Endpoints du Backend FastAPI (voir [backend/README.md](../backend/README.md)) :

| Fonctionnalité | Méthode | Endpoint |
|---|---|---|
| Envoyer un message | POST | `/chat/message` |
| Lister les conversations | GET | `/conversations` |
| Créer une conversation | POST | `/conversations` |
| Messages d'une conversation | GET | `/conversations/:id/messages` |
| Supprimer une conversation | DELETE | `/conversations/:id` |
| Avis sur une réponse (👍 / 👎, signalement) | PUT | `/conversations/:id/messages/:messageId/feedback` |
| Créer un compte, se connecter | POST | `/auth/register`, `/auth/login` |
| Administration | GET | `/admin/overview`, `/admin/questions`, `/admin/users` |
| État des services | GET | `/chat/health` |

Si le contrat évolue, seuls deux fichiers devraient changer :

1. [`src/services/endpoints.js`](src/services/endpoints.js) — chemins d'URL ;
2. [`src/services/http/mappers.js`](src/services/http/mappers.js) — conversion des JSON.

Les mappers acceptent déjà plusieurs variantes courantes (`snake_case` / `camelCase`, `id` / `_id`,
`{ answer, sources }` ou `{ message: {...} }`, listes nues ou emballées dans `{ items }`…).

Corps envoyé par `POST /chat/message` :

```json
{ "conversation_id": "abc", "message": "Question", "history": [{ "role": "user", "content": "…" }] }
```

Réponses acceptées, par exemple :

```json
{ "answer": "Texte Markdown", "sources": [{ "title": "Document", "url": "https://…", "excerpt": "…" }] }
```

Le Backend doit autoriser l'origine `http://localhost:5173` (CORS).

### Comptes et administration

- Toutes les pages exigent une connexion (`components/auth/guards.jsx`) ; `/admin` exige en plus le
  rôle administrateur. Ces contrôles guident l'utilisateur : c'est le Backend qui protège les données.
- Un jeton refusé par le Backend ferme la session et ramène à la page de connexion ; la page demandée
  est rouverte ensuite. L'état du chat est détruit avec la session.
- Les filtres de l'administration sont dans l'URL (`/admin/questions?avis=reported`).

### Trace de la réponse et avis

- Sous chaque réponse, le bloc dépliable « Comment cette réponse a été trouvée »
  (`AnswerTrace`) affiche la `trace` renvoyée par l'AI Engine et relayée par le Backend : texte
  réellement cherché (darija traduite, fautes corrigées), sujets détectés, étapes **réellement
  exécutées** avec leur durée mesurée, passages trouvés avec leur score et ceux qui ont été cités,
  identifiant de la requête. Sans trace (mode démo, AI Engine simulé), rien n'est affiché :
  l'interface n'invente aucune étape. Pendant l'attente, seul le message neutre « L'assistant
  rédige une réponse… » est affiché.
- `FeedbackBar` : 👍 / 👎 (un second clic annule) et « Signaler » avec un commentaire facultatif
  (1000 caractères au plus). L'avis est enregistré par le Backend (`PUT …/feedback`), puis gardé
  dans l'état du chat : il reste affiché après un rechargement. En mode démo, il est enregistré
  dans le `localStorage`.

## Mode démo

- Connexion avec n'importe quels identifiants, rien n'est vérifié. Une adresse qui commence par
  « admin » ouvre l'administration, dont les chiffres sont comptés sur les conversations de démonstration.
- Historique de 5 conversations d'exemple, réparties sur plusieurs dates.
- Réponses simulées selon des mots-clés (permis, carte grise, contrôle technique, véhicule, documents).
- Délai de génération simulé, annulable avec le bouton « Arrêter ».
- Données conservées dans le `localStorage` du navigateur. Pour réinitialiser :
  `localStorage.removeItem('narsa.mock.db.v1')` dans la console, puis recharger la page.

Mots-clés pour tester les états d'erreur :

| Message contenant | Effet simulé |
|-------------------|--------------|
| `#erreur` | Erreur serveur (500) |
| `#timeout` | Délai d'attente dépassé |
| `#reseau` | Serveur injoignable |

## Sécurité de l'affichage

- Le Markdown reçu est rendu **sans HTML brut** (`skipHtml`) : aucune injection de balises.
- Les URL `javascript:`, `data:`… sont neutralisées, dans le texte comme dans les sources.
- Les liens externes s'ouvrent avec `rel="noopener noreferrer"`.
- Les messages d'erreur affichés sont génériques ; le détail technique n'est jamais montré.

## Accessibilité

Navigation complète au clavier, lien « Aller au contenu », libellés sur tous les champs et boutons
icônes, zone de messages annoncée aux lecteurs d'écran (`role="log"`), boîte de dialogue native
(`<dialog>`), respect de `prefers-reduced-motion`, cibles tactiles d'au moins 44 px sur mobile.

## Ajouter l'arabe (RTL)

1. Créer `src/i18n/locales/ar.js` avec les mêmes clés que `fr.js`.
2. Le déclarer dans `src/i18n/config.js` avec `dir: 'rtl'`.
3. Appeler `setLocale('ar')` (via `useTranslation()`), par exemple depuis un sélecteur de langue.

L'attribut `dir` de `<html>` est mis à jour automatiquement. Les composants utilisent des classes
logiques (`ms-`, `pe-`, `start-`, `text-start`…) : la mise en page s'inverse sans autre modification.
