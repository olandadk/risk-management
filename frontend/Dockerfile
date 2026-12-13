# syntax=docker/dockerfile:1
FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build

# nginx-unprivileged kører som UID 101 og lytter på 8080 (ingen root-port).
# Fase 12: konfiguration ved runtime (ingen VITE_*-værdier bagt ind), så samme image digest
# promoveres mellem miljøer. Skabelonerne i /etc/nginx/templates udfyldes af imagets
# envsubst-trin ved start og skrives til /etc/nginx/conf.d (skrivbar for UID 101).
FROM nginxinc/nginx-unprivileged:1.31-alpine AS runtime
ENV RISK_API_UPSTREAM=http://backend:8000 \
    RISK_ENTRA_CLIENT_ID="" \
    RISK_ENTRA_AUTHORITY="" \
    RISK_ENTRA_API_SCOPE="" \
    RISK_ENTRA_LOGIN_ORIGIN=https://login.microsoftonline.com \
    RISK_CSP_CONNECT_EXTRA="" \
    NGINX_ENTRYPOINT_LOCAL_RESOLVERS=1 \
    NGINX_ENVSUBST_FILTER=^(RISK_|NGINX_LOCAL_RESOLVERS$)
USER root
# Fase 12 (Gate E, Trivy): seneste sikkerhedsopdateringer af Alpine-pakkerne.
RUN apk upgrade --no-cache && rm -f /etc/nginx/conf.d/default.conf
COPY nginx/templates/ /etc/nginx/templates/
COPY --from=build /app/dist /usr/share/nginx/html
USER 101
EXPOSE 8080
