FROM ghcr.io/astral-sh/uv:0.10.0 AS uv
FROM python:3.12-alpine AS backend
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
COPY packages packages
COPY services services
COPY apps/gateway apps/gateway
RUN apk upgrade --no-cache && apk add --no-cache libstdc++ libgcc \
    && apk add --no-cache --virtual .build build-base linux-headers \
    && uv sync --frozen --all-packages --no-dev --no-editable --no-cache \
    && apk del .build \
    && .venv/bin/python -c "import aiokafka, asyncpg, pymavlink.DFReader, pyulog, reportlab"
ENV PATH="/app/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 LOG_DIR=/tmp/logs
USER 10001:10001
ENTRYPOINT ["uvicorn"]

FROM node:22-alpine AS builder
WORKDIR /app
COPY packages/shared-typescript packages/shared-typescript
COPY apps/web apps/web
WORKDIR /app/apps/web
RUN npm ci && npm run build

FROM nginxinc/nginx-unprivileged:alpine AS web
USER root
RUN apk upgrade --no-cache
COPY infra/web.conf /etc/nginx/conf.d/default.conf
COPY --from=builder /app/apps/web/dist /usr/share/nginx/html
USER 101:101
