# Image de l'AI Engine — NARSA Chatbot
#
# Construction :  docker build -t narsa-ai-engine ./ai-engine
# Lancement    :  docker run -p 8001:8001 narsa-ai-engine
#
# Le modèle d'embeddings et l'index sont intégrés à l'image pendant la construction :
# le conteneur démarre en quelques secondes et n'a besoin d'aucun accès réseau.
# Tout est construit en root et appartient à root : l'utilisateur qui exécute le service
# peut lire le code, le modèle et l'index, mais ne peut pas les modifier.

FROM python:3.11-slim AS base

# Pas de fichiers .pyc, logs affichés immédiatement, pip sans cache ni vérification de version
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HF_HUB_DISABLE_TELEMETRY=1

# Utilisateur qui exécutera le service (voir USER plus bas). Il ne possède aucun fichier de /app :
# le conteneur peut tourner en lecture seule (docker run --read-only).
RUN useradd --create-home --uid 10001 appuser

WORKDIR /app

# Dépendances d'abord : cette couche reste en cache tant que requirements.lock ne change pas.
# requirements.lock fixe la version exacte et l'empreinte (hash) de chaque paquet, dépendances
# indirectes comprises : pip refuse tout fichier qui ne correspond pas (--require-hashes).
# --only-binary : uniquement des paquets précompilés (wheels), aucun script d'installation exécuté.
COPY requirements.lock .
RUN pip install --require-hashes --only-binary :all: -r requirements.lock

# Téléchargement du modèle (135 Mo, version figée dans config.py) dans sa propre couche :
# il n'est refait que si config.py ou rag/embedder.py change, pas à chaque modification d'une fiche.
# selected/ : modèle validé par la CI (index et réglages), vide pour une construction locale.
COPY config.py ./
COPY selected ./selected
COPY rag/__init__.py rag/embedder.py ./rag/
RUN python -c "from config import get_settings; \
    from rag.embedder import create_embedder; \
    create_embedder(get_settings())"

# Code et base de connaissances, puis construction de l'index (embeddings/), ou simple contrôle de
# celui de selected/ : il n'est reconstruit que s'il ne correspond pas aux fiches
COPY nlp ./nlp
COPY rag ./rag
COPY knowledge ./knowledge
COPY main.py schemas.py ./
RUN python -m rag.engine

# Image d'évaluation (docker compose --profile evaluation) : le même moteur, plus RAGAS et MLflow.
# Docker ne construit cette étape que si on la demande : l'image du service n'en contient rien.
# Le dossier evaluation/ est monté à l'exécution (voir docker-compose.yml).
FROM base AS evaluation
# Mêmes garanties que le service : versions et empreintes fixées (voir requirements.lock plus haut)
COPY requirements-eval.lock .
RUN pip install --require-hashes --only-binary :all: -r requirements-eval.lock
# Données du serveur MLflow : le volume Docker reprend le propriétaire de ce dossier
RUN install -d -o appuser /mlflow
USER appuser
# Aucune statistique d'usage envoyée aux éditeurs de RAGAS et de MLflow
ENV HF_HUB_OFFLINE=1 \
    RAGAS_DO_NOT_TRACK=true \
    MLFLOW_DISABLE_TELEMETRY=true \
    GIT_PYTHON_REFRESH=quiet
CMD ["python", "-m", "evaluation.evaluate"]

# Image du service (dernière étape : celle que « docker build » produit par défaut)
FROM base AS service

# Ne jamais exécuter le service en root
USER appuser

# À l'exécution, plus aucun téléchargement : un fichier manquant donne une erreur claire
ENV HF_HUB_OFFLINE=1

EXPOSE 8001

# Sain seulement si l'index est chargé : /v1/health répond 200 même en mode dégradé
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import json, urllib.request; r = json.load(urllib.request.urlopen('http://127.0.0.1:8001/v1/health', timeout=4)); raise SystemExit(0 if r['index_loaded'] else 1)"

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8001"]
