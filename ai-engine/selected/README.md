# ai-engine/selected

Modèle retenu par l'entraînement continu ([`evaluation/select_model.py`](../evaluation/select_model.py)) :

| Fichier | Contenu |
|---|---|
| `model.env` | le modèle d'embeddings et le seuil retenus, lus par `config.py` |
| `index.json`, `index.faiss` | l'index construit et évalué avec ce modèle |

**Le contenu de ce dossier n'est pas versionné** : la CI le produit, puis l'embarque dans l'image
Docker. L'index déployé est donc exactement celui qui a passé la validation. Dossier vide : l'AI
Engine utilise les réglages par défaut de `config.py`.
