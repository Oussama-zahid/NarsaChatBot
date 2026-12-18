# ai-engine/models

Poids de modèles IA téléchargés ou entraînés localement.

**Le contenu de ce dossier n'est pas versionné** (fichiers trop lourds pour Git).
Les modèles sont téléchargés depuis leur source officielle (ex. Hugging Face Hub)
ou partagés via l'espace de stockage de l'équipe.

Documentez ici le nom exact et la version de chaque modèle utilisé.

| Modèle | Usage | Source | Version |
|--------|-------|--------|---------|
| `paraphrase-multilingual-MiniLM-L12-v2`, fichier `onnx/model_quint8_avx2.onnx` (113 Mo) et `tokenizer.json` | Embeddings des passages et des questions (fr, ar, en), 384 dimensions | [Hugging Face, sentence-transformers](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2), licence Apache-2.0 | commit `e8f8c211226b894fcb81acc59f3b34ba3efd5f42` |

Le modèle est téléchargé automatiquement dans `models/paraphrase-multilingual-MiniLM-L12-v2/`
au premier démarrage de l'AI Engine (voir `rag/embedder.py`). Nom, version et fichier se
règlent dans `.env` : `EMBEDDING_MODEL`, `EMBEDDING_MODEL_REVISION`, `EMBEDDING_MODEL_FILE`.
