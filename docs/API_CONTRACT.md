# Contrat d'API — Backend ↔ AI Engine

| | |
|---|---|
| **Version** | 0.1 — **brouillon, à valider par les deux membres** |
| **Fournisseur** | AI Engine (Membre 2) |
| **Consommateur** | Backend (Membre 1) |
| **Transport** | HTTP, JSON, UTF-8 |
| **URL de base (dev)** | `http://localhost:8001` (variable `AI_ENGINE_URL` du backend) |

Ce document est la référence commune entre le Backend et l'AI Engine. Tant qu'il est respecté,
chaque membre peut développer son module de façon indépendante. Le Backend peut notamment
**simuler** (mock) les réponses ci-dessous en attendant l'implémentation du moteur.

> Les champs et valeurs ci-dessous sont une **proposition initiale**. Ils doivent être discutés,
> ajustés, puis le document passe en version 1.0.

---

## 1. Règles générales

- Toutes les requêtes et réponses sont en JSON (`Content-Type: application/json`).
- Les noms de champs sont en `snake_case`.
- Les endpoints sont préfixés par `/v1` ; un changement incompatible crée `/v2`.
- Toute modification du contrat se fait par Pull Request modifiant ce fichier, approuvée par les deux membres.
- Le Backend applique un délai maximal (`AI_ENGINE_TIMEOUT`, 30 s par défaut).

---

## 2. Endpoints

### 2.1 `GET /v1/health` — état du service

Permet au Backend de vérifier que l'AI Engine est disponible et prêt.

**Réponse `200 OK`**

```json
{
  "status": "ok",
  "version": "0.1.0",
  "index_loaded": true
}
```

| Champ | Type | Description |
|-------|------|-------------|
| `status` | `"ok"` \| `"degraded"` | État général du service |
| `version` | string | Version de l'AI Engine |
| `index_loaded` | boolean | L'index de recherche est chargé et utilisable |

---

### 2.2 `POST /v1/query` — poser une question

**Requête**

```json
{
  "question": "Texte de la question posée par l'utilisateur",
  "session_id": "a1b2c3d4",
  "language": "fr",
  "history": [
    { "role": "user", "content": "Question précédente" },
    { "role": "assistant", "content": "Réponse précédente" }
  ],
  "options": {
    "top_k": 5
  }
}
```

| Champ | Type | Obligatoire | Description |
|-------|------|-------------|-------------|
| `question` | string (1–2000 caractères) | oui | Question de l'utilisateur |
| `session_id` | string | non | Identifiant de conversation, pour le suivi |
| `language` | `"fr"` \| `"ar"` \| `"en"` \| `"auto"` | non (défaut `"auto"`) | Langue de la question *(liste à confirmer)* |
| `history` | array | non (défaut `[]`) | Derniers échanges ; `role` vaut `"user"` ou `"assistant"` |
| `options.top_k` | integer (1–20) | non (défaut `5`) | Nombre de passages récupérés |

**Réponse `200 OK`**

```json
{
  "answer": "Texte de la réponse générée",
  "sources": [
    {
      "document": "nom_du_document.pdf",
      "excerpt": "Passage utilisé pour construire la réponse…",
      "score": 0.87
    }
  ],
  "language": "fr",
  "confidence": 0.82,
  "processing_time_ms": 1240
}
```

| Champ | Type | Description |
|-------|------|-------------|
| `answer` | string | Réponse générée |
| `sources` | array | Passages utilisés (peut être vide) |
| `sources[].document` | string | Nom ou identifiant du document source |
| `sources[].excerpt` | string | Extrait pertinent |
| `sources[].score` | number (0–1) | Score de pertinence |
| `language` | string | Langue détectée ou utilisée |
| `confidence` | number (0–1) \| null | Confiance estimée ; `null` si non calculée |
| `processing_time_ms` | integer | Temps de traitement côté AI Engine |

**Absence de réponse fiable** : si aucun passage pertinent n'est trouvé, l'AI Engine renvoie
tout de même `200 OK` avec un message explicite dans `answer`, `sources: []` et une `confidence`
faible. Il ne doit pas inventer de réponse.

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
| 400 | `INVALID_REQUEST` | Champ manquant ou invalide |
| 422 | `VALIDATION_ERROR` | Erreur de validation des données |
| 503 | `NOT_READY` | Index ou modèle non chargé |
| 500 | `INTERNAL_ERROR` | Erreur inattendue |

Comportement attendu du Backend : en cas de `503`, d'erreur `5xx` ou de dépassement du délai,
il renvoie au Frontend un message d'erreur compréhensible, **sans** exposer le détail technique.

---

## 4. Points à décider ensemble

- [ ] Langues prises en charge (`fr`, `ar`, `en`, darija ?)
- [ ] Gestion de l'historique : côté Backend (envoyé à chaque requête) ou côté AI Engine
- [ ] Réponse en streaming (morceau par morceau) ou en une seule fois
- [ ] Authentification entre Backend et AI Engine (ex. clé partagée dans `.env`) en dehors du développement local
- [ ] Format exact des sources affichées à l'utilisateur

## 5. Historique des versions

| Version | Date | Changement |
|---------|------|------------|
| 0.1 | 2026-11-11 | Proposition initiale |
