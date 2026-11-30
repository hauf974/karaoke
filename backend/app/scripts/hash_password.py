"""Génère un hash bcrypt pour un mot de passe saisi au terminal.

Lancer :
    docker compose run --rm web python -m app.scripts.hash_password
ou :
    python backend/scripts/hash_password.py

Le mot de passe est lu sans écho. Rien n'est logué ni écrit sur disque.
Copier le hash affiché dans .env (ADMIN_PASSWORD_HASH ou REMOTE_PASSWORD_HASH).
"""

from getpass import getpass

from app.auth import hash_password


def main() -> None:
    first = getpass("Mot de passe : ")
    second = getpass("Confirmer    : ")
    if first != second:
        raise SystemExit("Les deux saisies diffèrent. Nouvel essai requis.")
    if len(first) < 8:
        raise SystemExit("Mot de passe trop court (minimum 8 caractères).")
    print(hash_password(first))


if __name__ == "__main__":
    main()
