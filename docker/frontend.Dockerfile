# Chitragupta frontend: the real production Next.js server (never the development mock client).
# Build context: the repository root (see .dockerignore). The image holds no credentials and no library data;
# /api is forwarded to the backend on 127.0.0.1:8000 inside the shared Compose network namespace.
ARG NODE_IMAGE=node:22-bookworm-slim@sha256:4b150b48b4116e2a22f2c39cc27025fbf4f153e2078fd3b14d159fdb5c7279da

FROM ${NODE_IMAGE} AS build
ENV NEXT_TELEMETRY_DISABLED=1 CHITRAGUPTA_STANDALONE=1
WORKDIR /app
COPY web/package.json web/package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY web/ ./
RUN npm run build

FROM ${NODE_IMAGE} AS runtime
LABEL org.opencontainers.image.title="chitragupta-frontend" \
      org.opencontainers.image.description="Chitragupta Next.js frontend (private, self-hosted)" \
      org.opencontainers.image.source="https://github.com/Abhi-lash19/chitragupta"
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=3000
WORKDIR /app
COPY --from=build /app/.next/standalone ./
COPY --from=build /app/.next/static ./.next/static
USER node
CMD ["node", "server.js"]
