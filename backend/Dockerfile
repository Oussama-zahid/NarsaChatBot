# Image du Backend FastAPI — NARSA Chatbot
#
# Construction :  docker build -t narsa-backend ./backend
# Lancement    :  docker run -p 8000:8000 -e AI_ENGINE_URL=http://hote:8001 narsa-backend

FROM python:3.11-slim

# Pas de fichiers .pyc, logs affichés immédiatement, pip sans cache ni vérification de version
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Dépendances d'abord : cette couche reste en cache tant que requirements.txt ne change pas
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app ./app
# Faux AI Engine (utilisé par docker-compose tant que ai-engine/ n'est pas implémenté)
COPY scripts ./scripts

# Ne jamais exécuter le serveur en root
RUN useradd --create-home --uid 10001 appuser
USER appuser

EXPOSE 8000

# Sain si le Backend répond (200 même quand l'AI Engine est indisponible).
# --timeout > AI_ENGINE_HEALTH_TIMEOUT (3 s), car /health interroge l'AI Engine.
HEALTHCHECK --interval=30s --timeout=6s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/chat/health', timeout=5)"

# Un seul processus : le stockage des conversations est en mémoire,
# plusieurs workers auraient chacun leur propre copie.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
