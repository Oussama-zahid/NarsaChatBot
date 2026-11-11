# ai-engine/data

Données sources du chatbot (documents, FAQ, textes réglementaires…).

**Le contenu de ce dossier n'est pas versionné** (voir `.gitignore`).
Seuls ce `README.md` et `.gitkeep` sont suivis par Git.

Organisation recommandée en local :

```text
data/
├── raw/         # documents d'origine, non modifiés
└── processed/   # données nettoyées / découpées (chunks)
```

Les données sont partagées hors GitHub : voir la section
« Gestion des données et des modèles » de `docs/PROJECT_ARCHITECTURE.md`.
