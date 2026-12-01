# syntax=docker/dockerfile:1.7
# Étape 1 : build du front React avec Vite.
FROM node:20-slim AS frontend
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# Étape 1 bis : tests du front (vitest). Non construite par `docker compose
# build` : lancement explicite avec `docker build --target frontend-test .`.
# Un test instable ne doit pas bloquer un déploiement en soirée.
FROM frontend AS frontend-test
RUN npm run test

# Étape 2 : image finale avec le backend FastAPI et les statiques du front.
FROM python:3.12-slim AS web

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY backend/pyproject.toml ./pyproject.toml
RUN pip install --upgrade pip && pip install .[test]

COPY backend/app ./app
COPY backend/tests ./tests

COPY --from=frontend /frontend/dist /app/static

RUN mkdir -p /data

EXPOSE 8000

CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
