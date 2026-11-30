#!/usr/bin/env python3
"""Mesure les temps de chaque étape d'un import, via l'API d'administration.

Le mot de passe d'administration est lu dans la variable d'environnement
ADMIN_PASSWORD et n'est jamais stocké ni écrit dans le rapport.

Exemples :
    ADMIN_PASSWORD=... python tools/measure_import.py "https://www.youtube.com/watch?v=..."
    ADMIN_PASSWORD=... python tools/measure_import.py --artist "Kevin MacLeod" --title "Sneaky Snitch"

Les temps par étape viennent des logs structurés du worker (docker compose logs).
Le pic mémoire est échantillonné avec docker stats, faute de pouvoir lire /proc
depuis l'extérieur du conteneur : c'est une approximation par excès de quelques secondes.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path

STEP_PATTERN = re.compile(r"event=step_finished job_id=(\d+) step=(\w+) seconds=([\d.]+)")
STEP_ORDER = ["download", "normalize", "separate", "lyrics"]
STEP_LABELS = {
    "download": "Téléchargement",
    "normalize": "Normalisation",
    "separate": "Séparation voix et instrumental",
    "lyrics": "Paroles",
}
FINAL_STATUSES = {"done", "error", "lyrics_missing"}
UNITS = {"b": 1, "kib": 1024, "mib": 1024**2, "gib": 1024**3, "kb": 1000, "mb": 1000**2, "gb": 1000**3}


def parse_step_times(logs: str, job_id: int) -> dict[str, float]:
    steps: dict[str, float] = {}
    for match in STEP_PATTERN.finditer(logs):
        if int(match.group(1)) == job_id:
            steps[match.group(2)] = float(match.group(3))
    return steps


def parse_memory(usage: str) -> float:
    """Convertit « 1.401GiB / 3GiB » (partie utilisée) en mégaoctets (Mio)."""
    used = usage.split("/")[0].strip()
    match = re.fullmatch(r"([\d.]+)\s*([A-Za-z]+)", used)
    if not match or match.group(2).lower() not in UNITS:
        raise ValueError(f"Format mémoire inconnu : {usage!r}")
    return float(match.group(1)) * UNITS[match.group(2).lower()] / 1024**2


def render_report(
    reference: str, job: dict, steps: dict[str, float], wall_seconds: float, peak_mib: float | None
) -> str:
    lines = [
        "# Rapport de mesure d'import",
        "",
        f"- Référence : {reference}",
        f"- Statut final : {job['status']}",
        f"- Durée totale (de la création à la fin) : {wall_seconds:.0f} s",
        f"- Pic mémoire du worker : {f'{peak_mib:.0f} Mio' if peak_mib is not None else 'non mesuré'}",
        "",
        "| Étape | Durée (s) |",
        "| --- | ---: |",
    ]
    for step in STEP_ORDER:
        if step in steps:
            lines.append(f"| {STEP_LABELS[step]} | {steps[step]:.1f} |")
    for step in sorted(set(steps) - set(STEP_ORDER)):
        lines.append(f"| {step} | {steps[step]:.1f} |")
    lines.append(f"| Total des étapes | {sum(steps.values()):.1f} |")
    if job.get("error_message"):
        lines += ["", f"Message d'erreur : {job['error_message']}"]
    return "\n".join(lines) + "\n"


class AdminClient:
    def __init__(self, base_url: str, password: str):
        self.base_url = base_url.rstrip("/")
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
        self.call("POST", "/api/admin/login", {"password": password})

    def call(self, method: str, path: str, body: dict | None = None) -> dict:
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(
            self.base_url + path, data=data, method=method, headers={"Content-Type": "application/json"}
        )
        with self.opener.open(request, timeout=30) as response:
            return json.loads(response.read() or b"{}")


class MemorySampler(threading.Thread):
    def __init__(self, container_id: str):
        super().__init__(daemon=True)
        self.container_id = container_id
        self.peak_mib: float | None = None
        self._stop_event = threading.Event()

    def run(self) -> None:
        while not self._stop_event.is_set():
            completed = subprocess.run(
                ["docker", "stats", "--no-stream", "--format", "{{.MemUsage}}", self.container_id],
                capture_output=True, text=True,
            )
            try:
                value = parse_memory(completed.stdout)
            except ValueError:
                continue
            self.peak_mib = max(self.peak_mib or 0.0, value)

    def stop(self) -> None:
        self._stop_event.set()
        self.join(timeout=10)


def compose(compose_dir: Path, *arguments: str) -> str:
    completed = subprocess.run(
        ["docker", "compose", *arguments], cwd=compose_dir, capture_output=True, text=True
    )
    return completed.stdout


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("url", nargs="?", help="Adresse de la vidéo")
    parser.add_argument("--artist")
    parser.add_argument("--title")
    parser.add_argument("--base-url", default="http://localhost:8080")
    parser.add_argument("--compose-dir", type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument("--output", type=Path, help="Fichier Markdown du rapport")
    parser.add_argument("--timeout", type=int, default=7200, help="Attente maximale en secondes")
    args = parser.parse_args()

    password = os.environ.get("ADMIN_PASSWORD")
    if not password:
        print("La variable d'environnement ADMIN_PASSWORD est requise.", file=sys.stderr)
        return 2
    if not args.url and not (args.artist and args.title):
        parser.error("indiquer une URL, ou à la fois --artist et --title")

    payload = {"youtube_url": args.url} if args.url else {"artist": args.artist, "title": args.title}
    reference = args.url or f"{args.artist} : {args.title}"

    try:
        client = AdminClient(args.base_url, password)
    except urllib.error.URLError as error:
        print(f"Connexion à l'administration impossible : {error}", file=sys.stderr)
        return 1

    container_id = compose(args.compose_dir, "ps", "-q", "worker").strip()
    sampler = MemorySampler(container_id) if container_id else None
    if sampler:
        sampler.start()

    started = time.monotonic()
    job = client.call("POST", "/api/admin/imports", payload)
    print(f"Import {job['id']} créé, attente de la fin…", file=sys.stderr)
    deadline = started + args.timeout
    while job["status"] not in FINAL_STATUSES and time.monotonic() < deadline:
        time.sleep(5)
        job = client.call("GET", f"/api/admin/imports/{job['id']}")
    wall_seconds = time.monotonic() - started
    if sampler:
        sampler.stop()

    logs = compose(args.compose_dir, "logs", "--no-log-prefix", "worker")
    report = render_report(
        reference, job, parse_step_times(logs, job["id"]), wall_seconds, sampler.peak_mib if sampler else None
    )
    print(report)
    if args.output:
        args.output.write_text(report, encoding="utf-8")
    return 0 if job["status"] in {"done", "lyrics_missing"} else 1


if __name__ == "__main__":
    sys.exit(main())
