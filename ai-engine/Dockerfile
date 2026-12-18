# Image de l'AI Engine — NARSA Chatbot
#
# Construction :  docker build -t narsa-ai-engine ./ai-engine
# Lancement    :  docker run -p 8001:8001 narsa-ai-engine
#
# Le modèle d'embeddings et l'index sont intégrés à l'image pendant la construction :
# le conteneur démarre en quelques secondes et n'a besoin d'aucun accès réseau.

FROM python:3.11-slim

# Pas de fichiers .pyc, logs affichés immédiatement, pip sans cache ni vérification de version
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HF_HUB_DISABLE_TELEMETRY=1

WORKDIR /app

# Dépendances d'abord : cette couche reste en cache tant que requirements.txt ne change pas
COPY requirements.txt .
RUN pip install -r requirements.txt

# Ne jamais exécuter le service en root. L'utilisateur possède /app : il y écrit le modèle
# et l'index pendant la construction, et pourrait reconstruire l'index si la configuration change.
RUN useradd --create-home --uid 10001 appuser && chown appuser /app
USER appuser

# Téléchargement du modèle (113 Mo, version figée dans config.py) dans sa propre couche :
# il n'est refait que si config.py ou rag/embedder.py change, pas à chaque modification d'une fiche.
COPY --chown=appuser config.py ./
COPY --chown=appuser rag/__init__.py rag/embedder.py ./rag/
RUN python -c "from config import get_settings; from rag.embedder import create_embedder; create_embedder(get_settings())"

# Code et base de connaissances, puis construction de l'index (embeddings/)
COPY --chown=appuser nlp ./nlp
COPY --chown=appuser rag ./rag
COPY --chown=appuser knowledge ./knowledge
COPY --chown=appuser main.py schemas.py ./
RUN python -m rag.engine

# À l'exécution, plus aucun téléchargement : un fichier manquant donne une erreur claire
ENV HF_HUB_OFFLINE=1

EXPOSE 8001

# Sain seulement si l'index est chargé : /v1/health répond 200 même en mode dégradé
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import json, urllib.request; r = json.load(urllib.request.urlopen('http://127.0.0.1:8001/v1/health', timeout=4)); raise SystemExit(0 if r['index_loaded'] else 1)"

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8001"]
