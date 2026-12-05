#!/bin/sh
# Démarre le serveur web de la recette avec des identifiants éphémères.
# Les mots de passe sont fictifs et déclarés dans compose.e2e.yml ; les hashs
# et le secret de session sont calculés à chaque démarrage, jamais écrits sur
# disque. Aucun fichier app.env n'est lu.
set -eu
ADMIN_PASSWORD_HASH=$(python -c 'import os; from app.auth import hash_password; print(hash_password(os.environ["E2E_ADMIN_PASSWORD"]))')
REMOTE_PASSWORD_HASH=$(python -c 'import os; from app.auth import hash_password; print(hash_password(os.environ["E2E_REMOTE_PASSWORD"]))')
SESSION_SECRET=$(python -c 'import secrets; print(secrets.token_urlsafe(32))')
export ADMIN_PASSWORD_HASH REMOTE_PASSWORD_HASH SESSION_SECRET
exec uvicorn app.main:create_app --factory --host 0.0.0.0 --port 8000
