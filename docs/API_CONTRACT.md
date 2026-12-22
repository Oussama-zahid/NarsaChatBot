# Contrat d'API — Backend ↔ AI Engine

| | |
|---|---|
| **Version** | 1.4 — stable (22 décembre 2026) |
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
- **Identifiant de requête** : le Backend envoie l'en-tête `X-Request-ID` (1 à 64 caractères
  parmi `A-Z a-z 0-9 _ -`). L'AI Engine le renvoie dans le même en-tête, le reprend dans son
  journal et dans `trace.request_id` ; absent ou invalide, il en crée un. Une même question porte
  ainsi le même identifiant dans les journaux des deux services et dans l'interface.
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
  "version": "0.10.0",
  "index_loaded": true,
  "answer_mode": "extractive"
}
```

| Champ | Type | Description |
|-------|------|-------------|
| `status` | `"ok"` \| `"degraded"` | `degraded` : l'index n'a pas pu être chargé au démarrage ; `/v1/query` répond alors `503` |
| `version` | string | Version de l'AI Engine |
| `index_loaded` | boolean | L'index de recherche est chargé et utilisable |
| `answer_mode` | `"extractive"` \| `"generative"` | Manière de rédiger les réponses (voir 2.3) : `generative` dès qu'un modèle de langage est configuré (Claude ou modèle local) ; `extractive` quand le service est `degraded` |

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
| `options.top_k` | integer (1–20) | non (défaut `5`) | Nombre de passages retenus après le classement (similarité et sujet de la question), avant le filtrage par score et par sujet |

**Langue (`auto`)** : arabe si plus de 30 % de ses lettres sont arabes, anglais si
elle contient plus de mots grammaticaux anglais que français, français sinon. La darija sert
seulement à la recherche : ses mots courants (« tomobil », « mamnou3 », « الطوموبيل »…) sont
traduits en français avant la recherche, et les fautes de frappe sur des mots de la base sont
corrigées (`trace.search_query`). La langue de la réponse reste celle de la question : darija en
lettres arabes → arabe, en lettres latines → français.

**Historique** : le Backend l'envoie à chaque requête (les `CHAT_HISTORY_MAX` = 10 derniers
messages) ; l'AI Engine ne garde aucun état entre deux requêtes. Il n'utilise que les questions
précédentes de l'utilisateur, pour comprendre une relance courte (6 mots au plus, par exemple
« Et pour une moto ? »). Les réponses précédentes de l'assistant ne sont pas utilisées : une
réponse ne s'appuie que sur les fiches de la base de connaissances.

**Réponse `200 OK`**

```json
{
  "answer": "Les tarifs sont réglementés et ne peuvent pas être modifiés par les centres. Selon l'annexe V du cahier des charges, la visite coûte **200 DH HT** pour un véhicule léger. […] **[Texte reproduit]**\n\n| Catégorie | Visite | Visite complémentaire |\n|---|---|---|\n| Véhicule léger (moins de 3,5 t) | 200 DH | 70 DH |\n…\n\n**Exemple.** Karim présente sa voiture au centre. […]\n\n**Lexique**\n\n…\n\n**Sources**\n\n- Fiche C5 (consultée le …) : …",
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
  "processing_time_ms": 24,
  "trace": {
    "request_id": "3f2a9c1e7b6d4e0f",
    "search_query": "Combien coûte la visite technique ?",
    "rewritten": false,
    "themes": [],
    "outcome": "answered",
    "answer_mode": "extractive",
    "min_score": 0.8,
    "retrieved": 5,
    "above_threshold": 5,
    "on_topic": 5,
    "passages": [
      { "document": "Fiche C5 — Tarifs de la visite technique", "section": "Résumé", "score": 0.909, "cited": true },
      { "document": "Fiche C5 — Tarifs de la visite technique", "section": "Conditions", "score": 0.9, "cited": false }
    ],
    "steps": [
      { "name": "analysis", "duration_ms": 0.72 },
      { "name": "embedding", "duration_ms": 15.82 },
      { "name": "retrieval", "duration_ms": 0.41 },
      { "name": "validation", "duration_ms": 0.09 },
      { "name": "selection", "duration_ms": 0.03 },
      { "name": "generation", "duration_ms": 7.05 }
    ],
    "total_ms": 24.12
  }
}
```

Réponse réelle de l'AI Engine 0.8.0, raccourcie (`[…]`, `…`) : seuls 2 des 5 passages de la trace
sont recopiés.

| Champ | Type | Description |
|-------|------|-------------|
| `answer` | string non vide | Réponse en Markdown (titres, gras, listes, tableaux, liens, citation), affichée par le Frontend |
| `sources` | array | Passages sur lesquels s'appuie la réponse, du plus au moins pertinent (similarité, et sujet de la question : l'ordre peut différer légèrement de celui des `score`) ; vide si aucun (voir 2.3) |
| `sources[].document` | string | Fiche d'origine, sous la forme « Fiche C5 — Titre » |
| `sources[].excerpt` | string | Texte du passage (100 mots au plus, sans Markdown) |
| `sources[].score` | number (0–1) | Similarité entre la question et le passage, arrondie au millième |
| `sources[].url` | string \| null | Lien cité dans la section du passage, sinon première source de la fiche ; pas toujours un site officiel (presse, guide), le niveau de preuve figure dans la fiche |
| `language` | `"fr"` \| `"ar"` \| `"en"` | Langue de la réponse |
| `confidence` | number (0–1) \| null | Score du meilleur passage trouvé, arrondi au centième ; `null` pour une salutation |
| `processing_time_ms` | integer | Temps de traitement côté AI Engine, rédaction comprise |
| `trace` | object \| null | Ce que l'AI Engine a réellement fait pour cette question (voir ci-dessous). Facultatif : un consommateur qui l'ignore reste compatible |

**Trace (`trace`)** : elle ne décrit que des étapes réellement exécutées, avec leur durée
mesurée (`time.perf_counter`). Une salutation ne liste que `analysis` ; une question refusée
s'arrête à `validation`. Rien n'est estimé ni simulé.

| Champ | Type | Description |
|-------|------|-------------|
| `request_id` | string | Identifiant de la requête (en-tête `X-Request-ID`, voir section 1) |
| `search_query` | string | Texte réellement cherché : relance complétée, darija traduite, fautes corrigées |
| `rewritten` | boolean | `search_query` diffère de la question reçue |
| `themes` | string[] | Sujets reconnus dans la question (`telephone`, `vitesse`, `ceinture`…) |
| `outcome` | `"answered"` \| `"not_found"` \| `"off_topic"` \| `"small_talk"` | Issue : réponse, rien de fiable trouvé, hors du domaine, salutation |
| `answer_mode` | `"extractive"` \| `"generative"` | Mode de rédaction **réellement utilisé** pour cette réponse (voir 2.3) : `extractive` si le modèle de langage a échoué ou si sa réponse a été écartée |
| `model` | string \| null | Modèle qui a rédigé la réponse (`"qwen3:8b"`, `"claude-opus-5-5"`) ; absent ou `null` en mode extractif |
| `min_score` | number | Seuil `RAG_MIN_SCORE` appliqué |
| `retrieved` / `above_threshold` / `on_topic` | integer | Passages trouvés, au-dessus du seuil, traitant du sujet de la question |
| `passages[]` | array | Passages trouvés : `document`, `section`, `score` (similarité, 0–1), `cited` (a servi à la réponse) |
| `steps[]` | array | Étapes exécutées, dans l'ordre : `name` (`analysis`, `embedding`, `retrieval`, `validation`, `selection`, `generation`) et `duration_ms` |
| `total_ms` | number | Somme des durées des étapes |

Chaque question produit aussi une ligne JSON dans le journal de l'AI Engine (`event: "query"`) :
identifiant, question tronquée à 200 caractères, texte cherché, sujets, issue, nombres de
passages, meilleurs scores, passages cités, durée de chaque étape et durée totale.

Une réponse cite au plus 3 fiches, et seulement des passages qui traitent du sujet de la
question quand celui-ci est reconnu (téléphone, distance de sécurité, accident… : contrôle de
pertinence de l'AI Engine). La plus proche est citée par 2 passages au plus et par son Résumé, la
réponse directe de la fiche, s'il traite lui aussi du sujet : il est ajouté s'il n'a pas été
trouvé, avec sa vraie similarité, même sous `RAG_MIN_SCORE`. Chacune des autres fiches est citée
par 1 passage, et seulement si son score est à 0,025 au plus de celui de la première : au-delà,
elle serait probablement hors sujet.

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
| `extractive` | Aucune clé d'API de modèle de langage configurée (cas par défaut) | **Réponse directe d'abord**, sans titre : la section de la fiche la plus proche qui traite du sujet de la question, puis son Résumé (sans étiquette). Les lignes sont recopiées telles qu'elles sont écrites dans la fiche (étiquettes de preuve [Officiel]… comprises), mais les lignes de liste, de tableau ou les phrases du Résumé qui portent sur **un autre sujet** que celui de la question sont retirées. Puis un exemple concret s'il traite du sujet, les fiches secondaires (titre « Fiche R3 — … »), un **conseil de prévention** sourcé (OMS) quand la question porte sur un comportement à risque (téléphone, ceinture, casque, enfants, piétons, vitesse, alcool), un lexique de 3 termes au plus, et enfin la liste **Sources** : 2 liens au plus par fiche, les sites officiels d'abord, marqués « (officielle) », avec la date de consultation. Le rappel de vérifier sur khadamatnarsa.ma et le sens des étiquettes présentes terminent la réponse |
| `generative` | Clé d'API Claude dans `ai-engine/.env` (prioritaire), ou `OLLAMA_URL` vers un serveur Ollama (modèle local, `qwen3:8b` par défaut ; c'est le réglage de Docker Compose) | **Claude** : réponse rédigée **à partir des seuls passages trouvés**, dans la langue de la question. **Modèle local** : réponse courte rédigée de la même façon, puis la mention « Réponse rédigée automatiquement par un modèle de langage local… En cas de différence, ce sont les extraits qui font foi », un trait (`---`) et les **extraits exacts** des fiches qu'il a citées (la réponse extractive limitée à ces fiches, sans conseil ni lexique) |

En mode `generative`, si l'appel au modèle échoue (réseau, quota, délai dépassé, refus du modèle)
ou si la réponse du modèle local est écartée par les contrôles de l'AI Engine (nombre absent des
passages et de la question, question en arabe sans réponse en arabe, réponse tronquée), l'AI Engine
renvoie la réponse extractive : la requête aboutit quand même en `200 OK`, et `trace.answer_mode`
vaut `extractive`.

| Cas | `answer` | `sources` | `confidence` |
|---|---|---|---|
| Question du domaine | Réponse | 1 à 5 passages | Score du meilleur passage |
| Aucun passage au-dessus de `RAG_MIN_SCORE` | Message explicite (« Je n'ai trouvé aucune information fiable… ») renvoyant vers khadamatnarsa.ma | `[]` | Score du meilleur passage (sous le seuil) |
| Question sans aucun mot du domaine (« Comment obtenir un passeport ? »), règle désactivable par `RAG_DOMAIN_FILTER` | Même message explicite | `[]` | Score du meilleur passage |
| La question a un sujet précis (« téléphone au volant ») et aucun passage retenu n'en traite : des passages proches du domaine ne suffisent pas | Même message explicite | `[]` | Score du meilleur passage |
| Mode `generative` : le modèle juge que les passages ne répondent pas à la question | Même message explicite | `[]` | Score du meilleur passage |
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

- [x] **Langues** : `fr`, `ar`, `en`, avec détection automatique (`auto`). La darija est
  traduite en français pour la recherche seulement (voir 2.2). Les fiches sont en français ; leurs
  titres sont traduits en arabe et en anglais pour la recherche.
- [x] **Traçabilité** : `X-Request-ID` de bout en bout et champ `trace` (étapes réellement
  exécutées, durées mesurées). Le Backend relaie la trace telle quelle au Frontend, qui l'affiche
  sous la réponse ; aucune étape n'est simulée côté interface.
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
| 1.1 | 2026-12-20 | Évolution compatible, aucun champ modifié : Résumé de la fiche la plus proche toujours cité ; autres fiches citées par 1 passage (au lieu de 2), seulement si leur score est proche de la première ; réponse extractive mise en forme comme les fiches, avec exemple, sources officielles et lexique |
| 1.2 | 2026-12-20 | Évolution compatible, aucun champ modifié : passages classés par similarité et par sujet de la question (`score` reste la similarité) ; contrôle de pertinence : seuls les passages qui traitent du sujet sont cités, « rien trouvé » si aucun n'en traite ; Résumé et exemple affichés seulement s'ils traitent du sujet ; `top_k` compte les passages après ce classement |
| 1.3 | 2026-12-21 | Évolution compatible : champ facultatif `trace` dans la réponse, en-tête `X-Request-ID` ; darija traduite et fautes corrigées pour la recherche ; réponse extractive recomposée (réponse directe d'abord, lignes d'un autre sujet retirées, conseil de prévention sourcé, sources en fin de réponse) |
| 1.4 | 2026-12-22 | Évolution compatible : champ facultatif `trace.model` ; `trace.answer_mode` donne le mode réellement utilisé (`extractive` après un repli) ; mode `generative` avec un modèle local (Ollama) : réponse rédigée suivie des extraits exacts des fiches citées |
