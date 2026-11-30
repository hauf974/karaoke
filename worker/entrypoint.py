"""Point d'entrée du worker.

Jalon 0 : squelette inactif, le pipeline d'import arrive au jalon 1.
"""

import signal
import time


def main() -> None:
    print("worker: en attente (placeholder jalon 0)", flush=True)
    stop = False

    def _handle(_signum, _frame):
        nonlocal stop
        stop = True

    signal.signal(signal.SIGTERM, _handle)
    signal.signal(signal.SIGINT, _handle)

    while not stop:
        time.sleep(60)

    print("worker: arrêt propre", flush=True)


if __name__ == "__main__":
    main()
