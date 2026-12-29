FROM node:22-slim AS web
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY frontend ./
RUN npm run build

FROM python:3.13-slim
RUN pip install --no-cache-dir uv && useradd --create-home --uid 10001 breachgrid && install -d -o breachgrid /data
WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock backend/README.md ./
RUN uv sync --locked --no-dev --no-install-project
COPY backend/breachgrid breachgrid
COPY backend/migrations migrations
COPY --from=web /src/frontend/dist /app/frontend/dist
ENV BREACHGRID_DATA_DIR=/data BREACHGRID_HOST=0.0.0.0 PATH=/app/backend/.venv/bin:$PATH PYTHONUNBUFFERED=1
USER breachgrid
VOLUME /data
EXPOSE 8400
HEALTHCHECK CMD ["python", "-c", "import urllib.request as r; r.urlopen(r.Request('http://127.0.0.1:8400/health/ready', headers={'Host': 'localhost'}))"]
# Refuses to start until BREACHGRID_BEHIND_TLS=true confirms that a reverse proxy provides HTTPS.
CMD ["python", "-m", "breachgrid", "serve"]
