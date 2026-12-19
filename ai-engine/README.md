# AI Engine — NARSA Chatbot

Service qui répond aux questions sur les démarches routières au Maroc à partir des fiches de
[`knowledge/`](knowledge/README.md). Le Backend l'appelle selon le contrat
[`docs/API_CONTRACT.md`](../docs/API_CONTRACT.md) : `GET /v1/health` et `POST /v1/query`.

## Démarrer

```bash
cd ai-engine
python -m venv .venv
.venv\Scripts\activate            # Windows (Linux/macOS : source .venv/bin/activate)
pip install -r requirements-dev.txt
uvicorn main:app --port 8001
```

Au premier démarrage, le modèle d'embeddings (113 Mo) est téléchargé dans `models/` et l'index
est construit dans `embeddings/` (une dizaine de secondes). Les démarrages suivants les réutilisent.
Le Backend le trouve à `http://localhost:8001` (variable `AI_ENGINE_URL`).

## Comment une question devient une réponse

```text
Indexation (au démarrage, si une fiche a changé)
  knowledge/*.md → en-tête YAML + texte (rag/knowledge.py)
               → sections de la fiche, puis passages de 50 mots au plus (nlp/chunking.py)
               → un vecteur de 384 nombres par passage (rag/embedder.py)
               → embeddings/index.json + vectors.npy (rag/index.py)

Requête (POST /v1/query, main.py)
  question (+ question précédente si c'est une relance courte)
     → vecteur → 5 passages les plus proches (similarité cosinus)
     → passages sous le score minimal écartés (RAG_MIN_SCORE = 0,45)
     → réponse citant au plus 3 fiches, avec leurs sources (rag/answer.py)
     → aucun passage retenu : « je n'ai trouvé aucune information fiable », sources vides
```

**Mode actuel : extractif.** Sans modèle de langage, l'AI Engine ne rédige pas : il cite les
passages trouvés, avec leur étiquette de preuve ([Officiel], [Secondaire]…). Il ne peut donc
rien inventer. La génération par Claude, qui reformulera ces passages en une vraie réponse,
viendra se brancher dans `rag/answer.py`.

| Dossier / fichier | Rôle |
|---|---|
| `main.py`, `schemas.py` | Endpoints du contrat, validation, format d'erreur `{"error": {"code", "message"}}` |
| `config.py` | Configuration (variables d'environnement ou `.env`, voir `.env.example`) |
| `nlp/` | Nettoyage du Markdown, détection de la langue, découpage en passages |
| `rag/` | Chargement des fiches, embeddings, index, moteur, mise en forme de la réponse |
| `evaluation/` | Jeu de questions annotées et mesure de la qualité de la recherche |
| `tests/` | Tests automatiques (faux modèle d'embeddings : rapides et sans téléchargement) |

## Choix techniques

- **Modèle d'embeddings** : `paraphrase-multilingual-MiniLM-L12-v2`, multilingue (une question en
  arabe retrouve une fiche en français), version quantifiée de 113 Mo, figée à un commit précis
  (voir [`models/README.md`](models/README.md)). Résultats : [`evaluation/README.md`](evaluation/README.md).
- **onnxruntime + tokenizers, sans PyTorch ni fastembed** : image Docker légère, et fastembed charge
  un module natif (`mmh3`) bloqué par certaines politiques de sécurité Windows.
- **numpy plutôt qu'une base vectorielle** : 605 passages tiennent en mémoire ; une recherche prend
  quelques millisecondes.
- **Passages de 50 mots au plus** : le modèle lit 128 tokens au maximum ; 0,5 % des passages
  dépassent légèrement cette limite et perdent leurs derniers mots dans l'index (pas dans l'extrait affiché).

## Dépendances

- `requirements.txt` : dépendances directes, avec des bornes de versions. C'est le fichier à modifier.
- `requirements.lock` : généré, ne pas modifier à la main. Il fixe la version exacte et l'empreinte
  de chaque paquet, dépendances indirectes comprises ; l'image Docker l'installe avec
  `pip install --require-hashes`. Après toute modification de `requirements.txt`, le régénérer
  (sous Linux, avec Python 3.11 comme l'image) :

```bash
docker run --rm -v "$PWD:/src" -w /src python:3.11-slim sh -c \
  "pip install pip-tools && pip-compile --generate-hashes --strip-extras --no-emit-index-url --output-file=requirements.lock requirements.txt"
```

## Tester

```bash
cd ai-engine
pytest --cov=.                  # tests (les tests du vrai modèle sont ignorés s'il n'est pas téléchargé)
ruff check . && ruff format --check .
python -m evaluation.evaluate   # qualité de la recherche avec le vrai modèle
```
