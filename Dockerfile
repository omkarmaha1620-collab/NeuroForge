FROM node:24-bookworm-slim AS client
WORKDIR /web
COPY frontend/package*.json ./
RUN --mount=type=secret,id=proxy_ca if [ -f /run/secrets/proxy_ca ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/proxy_ca; fi && npm ci --no-fund --no-audit
COPY frontend ./
RUN npm run build

FROM python:3.12-slim AS base
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /opt/neuroforge/backend
COPY backend/requirements.txt ./
RUN --mount=type=secret,id=proxy_ca if [ -f /run/secrets/proxy_ca ]; then export PIP_CERT=/run/secrets/proxy_ca; fi && pip install --no-cache-dir -r requirements.txt
COPY --chown=10001:10001 backend/ ./
USER 10001:10001

FROM docker:cli AS dockercli
FROM base AS worker
COPY --from=dockercli /usr/local/bin/docker /usr/local/bin/docker
CMD ["python","-m","app.worker"]

FROM base AS web
COPY --from=client --chown=10001:10001 /web/dist ../frontend/dist
EXPOSE 3000
CMD ["sh","-c","alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 3000 --no-access-log"]
