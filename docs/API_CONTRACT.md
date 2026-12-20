# Contrat d'API — Backend ↔ AI Engine

| | |
|---|---|
| **Version** | 1.0 — stable (19 décembre 2026) |
| **Fournisseur** | AI Engine (Membre 2) — `ai-engine/main.py`, `ai-engine/schemas.py` |
| **Consommateur** | Backend (Membre 1) — `backend/app/clients/ai_engine_client.py`, `backend/app/schemas/ai_engine.py` |
| **Transport** | HTTP, JSON, UTF-8 |
| **URL de base** | `http://localhost:8001` en développement, `http://ai-engine:8001` dans Docker Compose (variable `AI_ENGINE_URL` du Backend) |

Ce document est la référence commune entre le Backend et l'AI Engine. Tant qu'il est respecté,
chaque module peut évoluer de façon indépendante. Pour tester le Backend sans le vrai service, le
faux AI Engine `backend/scripts/mock_ai_engine.py` respecte ce contrat et simule les pannes.

La version 1.0 remplace la proposition 0.1 : elle décrit ce que les deux modules implémentent
réellement, et tranche les points laissés ouverts (section 4).

---

## 1. Règles générales

- Toutes les requêtes et réponses sont en JSON (`Content-Type: application/json`), encodé en UTF-8.
- Les noms de champs sont en `snake_case`.
- Les endpoints sont préfixés par `/v1`.
- **Évolution compatible** : ajouter un champ facultatif dans une réponse ne change pas de version
  d'endpoint. Le consommateur ignore les champs qu'il ne connaît pas (le Backend valide les
  réponses avec `extra="ignore"`).
- **Évolution incompatible** (champ supprimé ou renommé, type changé, champ obligatoire ajouté
  dans une requête) : nouveaux endpoints `/v2`, les `/v1` restant servis le temps de la migration.
- Toute modification du contrat modifie ce fichier et ajoute une ligne à l'historique (section 5).
- Délais côté Backend : `AI_ENGINE_TIMEOUT` = 25 s pour `/v1/query` (inférieur aux 30 s du
  Frontend, pour que le navigateur reçoive une erreur propre du Backend), 3 s pour `/v1/health`.
- L'AI Engine n'est joignable que depuis le réseau interne de Docker Compose (`expose`, aucun
  port publié) : pas d'authentification entre les deux services (voir section 4).

---

## 2. Endpoints

### 2.1 `GET /v1/health` — état du service

Permet au Backend de vérifier que l'AI Engine est disponible et prêt.

**Réponse `200 OK`**

```json
{
  "status": "ok",
  "version": "0.5.0",
  "index_loaded": true,
  "answer_mode": "extractive"
}
```

| Champ | Type | Description |
|-------|------|-------------|
| `status` | `"ok"` \| `"degraded"` | `degraded` : l'index n'a pas pu être chargé au démarrage ; `/v1/query` répond alors `503` |
| `version` | string | Version de l'AI Engine |
| `index_loaded` | boolean | L'index de recherche est chargé et utilisable |
| `answer_mode` | `"extractive"` \| `"generative"` | Manière de rédiger les réponses (voir 2.3) ; `extractive` quand le service est `degraded` |

L'endpoint répond `200 OK` dans les deux états : c'est `status` qui indique si le service est
utilisable. Le contrôle de santé Docker de l'AI Engine ne le déclare sain que si `index_loaded`
vaut `true`.

---

### 2.2 `POST /v1/query` — poser une question

**Requête**

```json
{
  "question": "Combien coûte la visite technique ?",
  "session_id": "a1b2c3d4",
  "language": "auto",
  "history": [
    { "role": "user", "content": "Où passer la visite technique ?" },
    { "role": "assistant", "content": "Dans un centre agréé…" }
  ],
  "options": {
    "top_k": 5
  }
}
```

| Champ | Type | Obligatoire | Description |
|-------|------|-------------|-------------|
| `question` | string (1–2000 caractères) | oui | Question de l'utilisateur ; une question faite uniquement d'espaces est refusée |
| `session_id` | string | non | Identifiant de conversation, réservé au suivi ; l'AI Engine ne conserve rien |
| `language` | `"fr"` \| `"ar"` \| `"en"` \| `"auto"` | non (défaut `"auto"`) | Langue de la réponse ; `auto` : détectée à partir de la question |
| `history` | array | non (défaut `[]`) | Échanges précédents, du plus ancien au plus récent ; `role` vaut `"user"` ou `"assistant"` |
| `options.top_k` | integer (1–20) | non (défaut `5`) | Nombre de passages recherchés avant le filtrage par score |

**Langue (`auto`)** : arabe si plus de 30 % de ses lettres sont arabes, anglais si
elle contient plus de mots grammaticaux anglais que français, français sinon. La darija n'est
pas traitée à part : écrite en lettres arabes, elle reçoit une réponse en arabe ; en lettres
latines, en français.

**Historique** : le Backend l'envoie à chaque requête (les `CHAT_HISTORY_MAX` = 10 derniers
messages) ; l'AI Engine ne garde aucun état entre deux requêtes. Il n'utilise que les questions
précédentes de l'utilisateur, pour comprendre une relance courte (6 mots au plus, par exemple
« Et pour une moto ? »). Les réponses précédentes de l'assistant ne sont pas utilisées : une
réponse ne s'appuie que sur les fiches de la base de connaissances.

**Réponse `200 OK`**

```json
{
  "answer": "Voici ce que disent les fiches de la base NARSA les plus proches de votre question :\n\n**Fiche C5 — Tarifs de la visite technique**\n…",
  "sources": [
    {
      "document": "Fiche C5 — Tarifs de la visite technique",
      "excerpt": "Poids lourd de 15 t ou plus — Visite : 400 DH ; Visite complémentaire : 140 DH…",
      "score": 0.908,
      "url": "https://www.lavieeco.com/?p=424196"
    }
  ],
  "language": "fr",
  "confidence": 0.91,
  "processing_time_ms": 8
}
```

| Champ | Type | Description |
|-------|------|-------------|
| `answer` | string non vide | Réponse en Markdown (gras, listes), affichée par le Frontend |
| `sources` | array | Passages sur lesquels s'appuie la réponse, du plus au moins pertinent ; vide si aucun (voir 2.3) |
| `sources[].document` | string | Fiche d'origine, sous la forme « Fiche C5 — Titre » |
| `sources[].excerpt` | string | Texte du passage (100 mots au plus, sans Markdown) |
| `sources[].score` | number (0–1) | Similarité entre la question et le passage, arrondie au millième |
| `sources[].url` | string \| null | Lien cité dans la section du passage, sinon première source de la fiche ; pas toujours un site officiel (presse, guide), le niveau de preuve figure dans la fiche |
| `language` | `"fr"` \| `"ar"` \| `"en"` | Langue de la réponse |
| `confidence` | number (0–1) \| null | Score du meilleur passage trouvé, arrondi au centième ; `null` pour une salutation |
| `processing_time_ms` | integer | Temps de traitement côté AI Engine, rédaction comprise |

Une réponse cite au plus 3 fiches, et au plus 2 passages par fiche.

**`confidence` n'est pas une probabilité.** C'est la similarité cosinus du meilleur passage
retrouvé, même quand il est sous le seuil. Avec le modèle actuel (`multilingual-e5-small`), une
question sans rapport obtient environ 0,77 et une question du domaine entre 0,81 et 0,92 (jeux
d'évaluation, voir `ai-engine/evaluation/README.md`) ; sous
`RAG_MIN_SCORE` (0,80), l'AI Engine répond qu'il n'a rien trouvé. L'échelle dépend du modèle
d'embeddings : la comparer à un seuil fixe côté Backend serait fragile. Le Backend la relaie, le
Frontend ne l'affiche pas.

---

### 2.3 Modes de rédaction et cas particuliers

| `answer_mode` | Quand | Contenu de `answer` |
|---|---|---|
| `extractive` | Aucune clé d'API de modèle de langage configurée (cas par défaut) | Les passages trouvés, cités tels quels, avec leur étiquette de preuve ([Officiel], [Secondaire]…) |
| `generative` | Clé d'API Claude configurée dans `ai-engine/.env` | Réponse rédigée par Claude **à partir des seuls passages trouvés**, dans la langue de la question |

En mode `generative`, si l'appel à Claude échoue (réseau, quota, délai dépassé, refus du modèle),
l'AI Engine renvoie la réponse extractive : la requête aboutit quand même en `200 OK`.

| Cas | `answer` | `sources` | `confidence` |
|---|---|---|---|
| Question du domaine | Réponse | 1 à 6 passages | Score du meilleur passage |
| Aucun passage au-dessus de `RAG_MIN_SCORE` | Message explicite (« Je n'ai trouvé aucune information fiable… ») renvoyant vers khadamatnarsa.ma | `[]` | Score du meilleur passage (sous le seuil) |
| Question sans aucun mot du domaine (« Comment obtenir un passeport ? »), règle désactivable par `RAG_DOMAIN_FILTER` | Même message explicite | `[]` | Score du meilleur passage |
| Mode `generative` : Claude juge que les passages ne répondent pas à la question | Même message explicite | `[]` | Score du meilleur passage |
| Message fait uniquement de salutations ou de remerciements (« Bonjour », « Merci », « مرحبا ») | Présentation de l'assistant | `[]` | `null` |

Dans tous ces cas, l'AI Engine n'invente pas de réponse : sans passage pertinent, il le dit.

---

## 3. Erreurs

Format commun à toutes les erreurs :

```json
{
  "error": {
    "code": "INVALID_REQUEST",
    "message": "Le champ 'question' est obligatoire."
  }
}
```

| Statut HTTP | `code` | Cas |
|-------------|--------|-----|
| 400 | `INVALID_REQUEST` | Corps qui n'est pas du JSON valide, ou champ obligatoire manquant |
| 422 | `VALIDATION_ERROR` | Champ présent mais invalide : question vide ou trop longue, `language` inconnue, `top_k` hors de 1–20, `role` inconnu |
| 503 | `NOT_READY` | Index non chargé (service en mode `degraded`) |
| 500 | `INTERNAL_ERROR` | Erreur inattendue ; le détail reste dans les journaux de l'AI Engine |

Comportement du Backend : en cas de `503`, d'erreur `5xx`, de réponse non conforme ou de
dépassement du délai, il renvoie au Frontend un message d'erreur compréhensible, **sans**
exposer le détail technique.

---

## 4. Décisions

- [x] **Langues** : `fr`, `ar`, `en`, avec détection automatique (`auto`). La darija n'est pas
  traitée à part (voir 2.2). Les fiches sont en français ; leurs titres sont traduits en arabe
  et en anglais pour la recherche.
- [x] **Historique** : géré par le Backend et envoyé à chaque requête ; l'AI Engine est sans état.
- [x] **Streaming** : non. La réponse arrive en une fois, dans le délai de 25 s du Backend.
- [x] **Format des sources** : `document`, `excerpt`, `score`, `url` (facultatif). Le Frontend
  affiche le titre, l'extrait et un lien vers la source officielle.
- [ ] **Authentification entre Backend et AI Engine** : inutile tant que l'AI Engine reste sur le
  réseau interne de Docker Compose. À ajouter (clé partagée dans un en-tête, lue depuis `.env`)
  avant tout déploiement où il serait joignable depuis l'extérieur.

## 5. Historique des versions

| Version | Date | Changement |
|---------|------|------------|
| 0.1 | 2026-11-11 | Proposition initiale |
| 1.0 | 2026-12-19 | Contrat aligné sur l'implémentation : champ `sources[].url`, détection de la langue, historique géré par le Backend, cas particuliers (salutation, rien trouvé), sens de `confidence`, champ `answer_mode` et modes de rédaction, erreurs précisées, règles d'évolution |
