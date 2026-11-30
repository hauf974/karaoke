FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /worker

COPY worker/pyproject.toml ./pyproject.toml
RUN pip install --upgrade pip && pip install .[test]

# Les modèles SQLAlchemy sont ceux du backend : copiés tels quels, ils
# s'importent comme `app.models` dans les deux conteneurs.
RUN mkdir app && touch app/__init__.py
COPY backend/app/models ./app/models

COPY worker/entrypoint.py ./entrypoint.py
COPY worker/worker ./worker
COPY worker/tests ./tests

CMD ["nice", "-n", "19", "ionice", "-c", "3", "python", "entrypoint.py"]
