"""Vérifie qu'un mot de passe saisi correspond au hash courant.

Utile pour diagnostiquer un login qui échoue :
    docker compose exec web python -m app.scripts.check_password admin

Lit ADMIN_PASSWORD_HASH ou REMOTE_PASSWORD_HASH dans les variables
d'environnement du conteneur (donc le hash effectivement actif).
"""

import os
import sys
from getpass import getpass

from app.auth import verify_password

ENV_VARS = {
    "admin": "ADMIN_PASSWORD_HASH",
    "remote": "REMOTE_PASSWORD_HASH",
}


def main() -> None:
    if len(sys.argv) != 2 or sys.argv[1] not in ENV_VARS:
        raise SystemExit("Usage : check_password <admin|remote>")
    space = sys.argv[1]
    env_var = ENV_VARS[space]
    hashed = os.environ.get(env_var, "")
    if not hashed:
        raise SystemExit(f"{env_var} absent de l'environnement du conteneur.")
    password = getpass(f"Mot de passe à tester pour {space} : ")
    if verify_password(password, hashed):
        print("OK : correspond au hash courant.")
    else:
        print("KO : ne correspond pas. Régénérer le hash avec hash_password,")
        print("puis recréer le conteneur (docker compose up -d --force-recreate web).")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
