# ai-engine/models

Poids de modèles IA téléchargés ou entraînés localement.

**Le contenu de ce dossier n'est pas versionné** (fichiers trop lourds pour Git).
Les modèles sont téléchargés depuis leur source officielle (ex. Hugging Face Hub)
ou partagés via l'espace de stockage de l'équipe.

Documentez ici le nom exact et la version de chaque modèle utilisé.

| Modèle | Usage | Source | Version |
|--------|-------|--------|---------|
| `multilingual-e5-small`, fichier `onnx/model_qint8_avx512_vnni.onnx` (118 Mo) et `tokenizer.json` (17 Mo) | Embeddings des passages et des questions (fr, ar, en), 384 dimensions, préfixes `query:` / `passage:` | [Hugging Face, intfloat](https://huggingface.co/intfloat/multilingual-e5-small), licence MIT | commit `614241f622f53c4eeff9890bdc4f31cfecc418b3` |

Le modèle est téléchargé automatiquement dans `models/multilingual-e5-small/` au premier
démarrage de l'AI Engine (voir `rag/embedder.py`). Nom, version et fichier se règlent dans
`.env` : `EMBEDDING_MODEL`, `EMBEDDING_MODEL_REVISION`, `EMBEDDING_MODEL_FILE`.

Ancien modèle, remplacé le 19 décembre 2026 (voir `evaluation/README.md`) :
`sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`. Si son dossier existe encore
dans `models/`, il peut être supprimé.
