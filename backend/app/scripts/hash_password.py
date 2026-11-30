"""Génère les hashs bcrypt pour ADMIN_PASSWORD_HASH et REMOTE_PASSWORD_HASH.

Lancer :
    docker compose run --rm web python -m app.scripts.hash_password
ou, hors Docker :
    python backend/scripts/hash_password.py

Mode interactif : pour chaque espace (admin, remote), demande le mot de
passe deux fois sans écho et met à jour la ligne correspondante dans
app.env (en place, les autres lignes sont préservées). Taper simplement
« Entrée » pour sauter un espace et garder celui déjà en place.

Chemin du fichier app.env :
  1. $APP_ENV_PATH s'il est défini ;
  2. /app/app.env s'il existe (cas Docker, fichier monté en volume) ;
  3. ./app.env relativement au répertoire courant.
"""

import os
from getpass import getpass
from pathlib import Path

from app.auth import hash_password

SPACES: list[tuple[str, str]] = [
    ("admin", "ADMIN_PASSWORD_HASH"),
    ("remote", "REMOTE_PASSWORD_HASH"),
]

MIN_LEN = 8


def prompt_for(space: str) -> str | None:
    label = f"Mot de passe {space}"
    first = getpass(f"{label} (Entrée pour passer) : ")
    if not first:
        return None
    if len(first) < MIN_LEN:
        raise SystemExit(f"Mot de passe trop court (minimum {MIN_LEN} caractères).")
    second = getpass(f"Confirmer {space:<6}                     : ")
    if first != second:
        raise SystemExit("Les deux saisies diffèrent. Nouvel essai requis.")
    return first


def resolve_env_path() -> Path:
    override = os.environ.get("APP_ENV_PATH")
    if override:
        return Path(override)
    docker_path = Path("/app/app.env")
    if docker_path.exists():
        return docker_path
    return Path("app.env")


def update_env_file(path: Path, updates: dict[str, str]) -> None:
    lines = path.read_text().splitlines() if path.exists() else []
    remaining = dict(updates)
    new_lines: list[str] = []
    for line in lines:
        stripped = line.lstrip()
        if "=" in stripped and not stripped.startswith("#"):
            key = stripped.split("=", 1)[0].strip()
            if key in remaining:
                new_lines.append(f"{key}={remaining.pop(key)}")
                continue
        new_lines.append(line)
    for key, value in remaining.items():
        new_lines.append(f"{key}={value}")
    path.write_text("\n".join(new_lines) + "\n")


def main() -> None:
    results: dict[str, str] = {}
    for space, env_var in SPACES:
        password = prompt_for(space)
        if password is None:
            continue
        results[env_var] = hash_password(password)

    if not results:
        raise SystemExit("Rien à générer.")

    path = resolve_env_path()
    try:
        update_env_file(path, results)
    except (OSError, PermissionError) as error:
        print(f"Échec d'écriture dans {path} : {error}")
        print("Copier ces lignes à la main dans app.env :")
        for env_var, value in results:
            print(f"{env_var}={value}")
        raise SystemExit(1)

    print()
    print(f"{path} mis à jour pour : {', '.join(results)}.")
    print("Recréer le conteneur pour prendre en compte les nouveaux hashs :")
    print("    docker compose up -d --force-recreate web")


if __name__ == "__main__":
    main()
