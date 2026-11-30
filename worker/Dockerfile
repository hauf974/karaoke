# Worker placeholder. Le pipeline d'import arrive au jalon 1.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /worker

COPY worker/entrypoint.py ./entrypoint.py

CMD ["python", "entrypoint.py"]
