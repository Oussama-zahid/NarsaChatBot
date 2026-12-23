# ai-engine/embeddings

Index de recherche généré à partir des fiches de `knowledge/` (voir `rag/index.py`) :

| Fichier | Contenu |
|---|---|
| `index.json` | les passages (texte, fiche, section, lien) et l'empreinte des données utilisées |
| `index.faiss` | l'index FAISS : un vecteur de 384 nombres par passage |

**Le contenu de ce dossier n'est pas versionné** : ce sont des artefacts
**régénérables**. On versionne le code qui les produit, pas le résultat.

L'index est reconstruit automatiquement au démarrage dès qu'une fiche, le modèle ou le
découpage change. Pour le reconstruire à la main : `python -m rag.engine` (depuis `ai-engine/`).
