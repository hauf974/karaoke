"""Point d'entrée hors module pour la commande de hash.

Utilisation :
    python backend/scripts/hash_password.py
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.scripts.hash_password import main  # noqa: E402

if __name__ == "__main__":
    main()
