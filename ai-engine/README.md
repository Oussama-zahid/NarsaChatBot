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

Au premier démarrage, le modèle d'embeddings (135 Mo) est téléchargé dans `models/` et l'index
est construit dans `embeddings/` (une dizaine de secondes). Les démarrages suivants les réutilisent.
Le Backend le trouve à `http://localhost:8001` (variable `AI_ENGINE_URL`).

## Comment une question devient une réponse

```text
Indexation (au démarrage, si une fiche a changé)
  knowledge/*.md → en-tête YAML + texte (rag/knowledge.py)
               → sections de la fiche, puis passages de 100 mots au plus (nlp/chunking.py)
               → texte indexé : titre (+ titres arabe et anglais), section, passage
               → un vecteur de 384 nombres par passage, préfixe « passage: » (rag/embedder.py)
               → embeddings/index.json + vectors.npy (rag/index.py)

Requête (POST /v1/query, main.py)
  langue de la réponse : celle demandée, ou détectée (arabe, anglais, sinon français)
  salutation seule (« Bonjour », « Merci ») → message de présentation, sans recherche
  question (+ question précédente si c'est une relance courte)
     → vecteur, préfixe « query: » → 5 passages les plus proches (similarité cosinus)
     → passages sous le score minimal écartés (RAG_MIN_SCORE = 0,80)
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
| `evaluation/` | Jeux de questions annotées (dev et test) et mesure de la qualité de la recherche |
| `tests/` | Tests automatiques (faux modèle d'embeddings : rapides et sans téléchargement) |

## Choix techniques

- **Modèle d'embeddings** : `multilingual-e5-small`, entraîné pour retrouver des documents à partir
  d'une question, multilingue (une question en arabe retrouve une fiche en français), version
  quantifiée de 118 Mo, figée à un commit précis (voir [`models/README.md`](models/README.md)).
  Il a remplacé `paraphrase-multilingual-MiniLM-L12-v2` : bonne fiche en 1re position pour 70 % des
  questions du jeu test, contre 45 % (détails et pistes écartées : [`evaluation/README.md`](evaluation/README.md)).
- **onnxruntime + tokenizers, sans PyTorch ni fastembed** : image Docker légère, et fastembed charge
  un module natif (`mmh3`) bloqué par certaines politiques de sécurité Windows.
- **numpy plutôt qu'une base vectorielle** : 407 passages tiennent en mémoire ; une recherche prend
  quelques millisecondes.
- **Passages de 100 mots au plus** : meilleurs résultats que 50 ou 150 mots ; le modèle lit jusqu'à
  512 tokens, aucun passage n'est tronqué.
- **Titres des fiches traduits en arabe et en anglais** (`titre_ar`, `titre_en` dans l'en-tête) et
  ajoutés au texte indexé : une question en arabe retrouve mieux une fiche rédigée en français
  (MRR de 0,49 à 0,62 sur les questions en arabe du jeu test). Traduire 58 titres coûte moins
  que traduire les fiches entières, qu'il faudrait tenir à jour en trois langues.
- **Détection de la langue sans bibliothèque** (`nlp/text.py`) : l'arabe par son alphabet,
  l'anglais en comptant ses mots grammaticaux (« the », « how », « my »…) face aux mots français.
  Les questions sont courtes, et les bibliothèques de détection sont peu fiables sur quelques mots.
- **Salutations reconnues par une règle** (`nlp/text.py`) plutôt que par le score : les scores e5
  sont tassés et « Bonjour » obtiendrait un score proche de celui d'une vraie question.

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
python -m evaluation.evaluate   # qualité de la recherche avec le vrai modèle (jeux dev et test)
```
