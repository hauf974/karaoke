# Étape 1 : environnement Python complet (torch CPU, demucs, modèle préchargé).
# Les outils de compilation restent dans cette étape et n'alourdissent pas l'image finale.
FROM python:3.12-slim AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HF_HOME=/opt/hf

RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential \
    && rm -rf /var/lib/apt/lists/*

RUN python -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH

# Torch CPU d'abord : sans cela, pip tirerait la version CUDA, bien plus lourde.
RUN pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu

WORKDIR /build
COPY worker/pyproject.toml ./pyproject.toml
RUN pip install .[test]

# Préchargement du modèle pour éviter un téléchargement lors du premier import.
RUN python -c "from demucs.pretrained import get_model; get_model('mdx_extra_q')"

# Étape 2 : image d'exécution.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HF_HOME=/opt/hf \
    HF_HUB_OFFLINE=1 \
    PATH=/opt/venv/bin:$PATH

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /opt/venv /opt/venv
COPY --from=builder /opt/hf /opt/hf

WORKDIR /worker

# Les modèles SQLAlchemy sont ceux du backend : copiés tels quels, ils
# s'importent comme `app.models` dans les deux conteneurs.
RUN mkdir app && touch app/__init__.py
COPY backend/app/models ./app/models

COPY worker/entrypoint.py ./entrypoint.py
COPY worker/worker ./worker
COPY worker/tests ./tests
COPY worker/pyproject.toml ./pyproject.toml

CMD ["nice", "-n", "19", "ionice", "-c", "3", "python", "entrypoint.py"]
