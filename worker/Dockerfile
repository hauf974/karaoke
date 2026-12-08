# Image en une seule étape : la copie de l'environnement Python d'une étape de
# construction vers l'image finale doublait l'espace disque (environ 3 Go de plus
# depuis l'ajout de Whisper), au-delà de ce que le serveur de dev peut offrir.
# Les outils de compilation sont installés puis retirés dans la même couche.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HF_HOME=/opt/hf \
    WORKER_WHISPER_ROOT=/opt/whisper \
    PATH=/opt/venv/bin:$PATH

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

# yt-dlp a besoin d'un moteur JavaScript pour YouTube (défis de signature) :
# sans lui, des formats manquent ou le téléchargement échoue.
COPY --from=denoland/deno:bin-2.5.6 /deno /usr/local/bin/deno

RUN python -m venv /opt/venv

# Torch CPU d'abord : sans cela, pip tirerait la version CUDA, bien plus lourde.
RUN pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu

WORKDIR /build
COPY worker/pyproject.toml ./pyproject.toml
# diffq se compile. openai-whisper tire triton (noyaux CUDA), inutile en
# PyTorch CPU et lourd : retiré dans la même couche que le compilateur.
RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential \
    && pip install .[test] \
    && pip uninstall -y triton \
    && apt-get purge -y --auto-remove build-essential \
    && rm -rf /var/lib/apt/lists/*

# Préchargement du modèle pour éviter un téléchargement lors du premier import.
RUN python -c "from demucs.pretrained import get_model; get_model('mdx_extra_q')"

# Poids Whisper préchargés : jamais de téléchargement en soirée (HF_HUB_OFFLINE
# ci-dessous). Liste « moteur:modèle » séparée par des espaces ; elle doit
# contenir le couple choisi par WORKER_WHISPER_ENGINE et WORKER_WHISPER_MODEL
# (voir docker-compose.yml), sinon le calage est sauté (jamais d'échec d'import).
ARG WHISPER_PRELOAD="openai:small"
RUN mkdir -p /opt/whisper && for spec in $WHISPER_PRELOAD; do \
      engine="${spec%%:*}"; name="${spec#*:}"; \
      if [ "$engine" = "openai" ]; then \
        python -c "import sys, whisper; whisper._download(whisper._MODELS[sys.argv[1]], '/opt/whisper', False)" "$name"; \
      elif [ "$engine" = "faster-whisper" ]; then \
        python -c "import sys; from faster_whisper.utils import download_model; download_model(sys.argv[1])" "$name"; \
      else echo "Moteur Whisper inconnu : $engine" >&2; exit 1; fi; \
    done

ENV HF_HUB_OFFLINE=1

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
