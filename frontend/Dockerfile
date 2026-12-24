# Image du Frontend — NARSA Chatbot
# Étape 1 : build Vite (Node). Étape 2 : fichiers statiques servis par Nginx (sans Node).
#
# Les variables VITE_* sont figées AU BUILD (Vite les inscrit dans le JavaScript) :
# on les passe donc en arguments de construction, pas en variables d'exécution.

FROM node:22-alpine AS build
WORKDIR /app

# Dépendances d'abord : couche en cache tant que package*.json ne change pas
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund

COPY . .

# /api : URL relative, relayée au Backend par Nginx (même origine, pas de CORS)
ARG VITE_API_BASE_URL=/api
ARG VITE_USE_MOCK_API=false
ARG VITE_API_TIMEOUT_MS=30000
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL \
    VITE_USE_MOCK_API=$VITE_USE_MOCK_API \
    VITE_API_TIMEOUT_MS=$VITE_API_TIMEOUT_MS
RUN npm run build

# Image Nginx officielle non-root (utilisateur nginx, port 8080)
FROM nginxinc/nginx-unprivileged:1.27-alpine
# Adresse du Backend, réglable au démarrage : « backend » dans Docker Compose, localhost sur Azure, où
# les conteneurs d'une même application partagent leur réseau. Le filtre protège les variables de
# Nginx ($host, $uri…), qui s'écrivent de la même façon.
ENV BACKEND_URL=http://backend:8000 \
    NGINX_ENVSUBST_FILTER=^BACKEND_URL$
COPY nginx.conf /etc/nginx/templates/default.conf.template
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
    CMD wget -q --spider http://127.0.0.1:8080/ || exit 1
