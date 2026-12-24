# Image du Backend FastAPI — NARSA Chatbot
#
# Construction :  docker build -t narsa-backend ./backend
# Lancement    :  docker compose up (à la racine) : le Backend a besoin de SQL Server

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

# Ne jamais exécuter le serveur en root
RUN useradd --create-home --uid 10001 appuser
USER appuser

# Commit de l'image, publié par GET /api/metrics (docker build --build-arg REVISION=…)
ARG REVISION=local
ENV APP_REVISION=$REVISION

EXPOSE 8000

# Sain si le Backend répond (200 même quand l'AI Engine est indisponible).
# --timeout > AI_ENGINE_HEALTH_TIMEOUT (3 s), car /health interroge l'AI Engine.
HEALTHCHECK --interval=30s --timeout=6s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/chat/health', timeout=5)"

# Un seul processus : le compteur d'essais de connexion est en mémoire
# (app/services/attempt_limiter.py), plusieurs workers auraient chacun le leur.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
