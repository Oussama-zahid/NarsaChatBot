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
     → aucun passage retenu, ou aucun mot du domaine dans la question (« passeport ») :
       « je n'ai trouvé aucune information fiable », sources vides
     → passages retenus (3 fiches au plus) :
         mode génératif : Claude rédige la réponse à partir de ces seuls passages (rag/generator.py)
         mode extractif, ou si l'appel à Claude échoue : passages cités tels quels (rag/answer.py)
```

## Deux modes de réponse

| Mode | Quand | Réponse |
|---|---|---|
| **Extractif** (par défaut) | `LLM_API_KEY` vide | Les passages trouvés, cités tels quels avec leur étiquette de preuve ([Officiel], [Secondaire]…). Rien ne peut être inventé, mais la réponse n'est pas rédigée. |
| **Génératif** | `LLM_API_KEY` renseignée dans `ai-engine/.env` | Claude (`claude-opus-5-5`) rédige une réponse courte dans la langue de la question, en citant les fiches ([C5]). Il ne s'appuie que sur les passages transmis et répond « rien trouvé » s'ils ne répondent pas à la question. |

`GET /v1/health` indique le mode actif (`answer_mode`). En mode génératif, si l'appel échoue
(réseau, crédit épuisé, délai de 20 s dépassé, refus du modèle), l'AI Engine renvoie la réponse
extractive : l'utilisateur reçoit toujours une réponse, et l'avertissement est écrit dans les journaux.

**Activer Claude.** Créer une clé sur [platform.claude.com](https://platform.claude.com) (compte
Claude Console, distinct d'un abonnement claude.ai, avec des crédits), puis :

```bash
cp ai-engine/.env.example ai-engine/.env   # puis renseigner LLM_API_KEY=… dans ai-engine/.env
docker compose up -d ai-engine            # ou relancer uvicorn : la clé est lue au démarrage
```

La clé se met **uniquement** dans `ai-engine/.env` (ignoré par git, lu par Docker Compose), jamais
dans une variable d'environnement du système. Le service n'utilise que cette clé : ni la variable
`ANTHROPIC_API_KEY`, ni une connexion `ant auth login` présentes sur la machine.

**Coût et données.** Chaque question envoie à Anthropic la question, la question précédente si
c'est une relance, et les passages retrouvés (environ 2 000 tokens). Au tarif de
`claude-opus-5-5` (4 $ par million de tokens en entrée, 20 $ en sortie), une question coûte
de l'ordre de 1 à 3 centimes de dollar ; les salutations et les questions sans passage
pertinent ne déclenchent aucun appel. L'évaluation (`evaluation/`) n'appelle jamais Claude.

| Dossier / fichier | Rôle |
|---|---|
| `main.py`, `schemas.py` | Endpoints du contrat, validation, format d'erreur `{"error": {"code", "message"}}` |
| `config.py` | Configuration (variables d'environnement ou `.env`, voir `.env.example`) |
| `nlp/` | Nettoyage du Markdown, détection de la langue, découpage en passages |
| `rag/` | Chargement des fiches, embeddings, index, moteur, réponse extractive (`answer.py`) ou rédigée par Claude (`generator.py`) |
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
- **Vocabulaire du domaine** (`nlp/text.py`) : une question sans aucun mot des démarches
  routières (permis, voiture, amende, رخصة, licence…) reçoit « rien trouvé ». Les scores d'e5 ne
  séparent pas « Comment obtenir un passeport ? » d'une vraie question ; cette règle en écarte
  4 sur 5 sur le jeu test, pour 1 vraie question rejetée sur 66 (`RAG_DOMAIN_FILTER=false` la
  désactive).
- **Claude, en sortie structurée** (`rag/generator.py`, SDK officiel `anthropic`) : Claude renvoie
  la réponse, les fiches utilisées (elles deviennent les sources) et s'il a pu répondre. Il peut
  ainsi écarter une question hors sujet que le seuil et le vocabulaire laissent passer
  (« Quelle voiture acheter avec 100 000 DH ? »).
  Effort `low` (reformuler quelques passages ne demande pas plus) ; un seul essai de 20 s au
  plus, pour rester sous le délai du Backend (25 s) ; repli côté serveur activé
  (`fallbacks="default"`) : si le modèle décline une requête, l'API la relance sur un autre modèle.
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
pytest --cov=.                  # tests (faux Claude, aucun appel réseau ; tests du vrai modèle ignorés s'il est absent)
ruff check . && ruff format --check .
python -m evaluation.evaluate   # qualité de la recherche avec le vrai modèle (jeux dev et test)
```
