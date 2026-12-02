#!/usr/bin/env python3
"""Agent local : prend les demandes de chansons du serveur, les traite sur ce PC, renvoie le résultat.

À lancer depuis un terminal sur le PC utilisé pour ouvrir /admin. L'agent se signale au
serveur, envoie un signe de vie toutes les 10 secondes, prend les demandes en attente une
par une, exécute le pipeline complet (yt-dlp, normalisation, Demucs, paroles), puis envoie
le bundle fini à la bibliothèque du serveur.

Prérequis et installation : voir l'en-tête de tools/local_import.py (y compris
l'installation CUDA sous Windows et la variable KARAOKE_DEVICE).

Utilisation (le mot de passe d'administration est lu dans ADMIN_PASSWORD, jamais stocké) :

  Linux ou macOS (bash) :
    ADMIN_PASSWORD=... python tools/local_worker.py --server https://karaoke.example.org

  Windows (PowerShell, la syntaxe ci-dessus ne fonctionne pas) :
    $env:ADMIN_PASSWORD = "..."
    python tools/local_worker.py --server https://karaoke.example.org

Ctrl+C (ou SIGTERM) demande un arrêt propre : l'étape en cours se termine, puis l'agent se
désenregistre et la demande qu'il tenait retourne dans la file. Un second Ctrl+C arrête tout
de suite.
"""

import argparse
import logging
import os
import signal
import socket
import sys
import tempfile
import threading
import uuid
from collections.abc import Callable
from pathlib import Path

import requests

import local_import
from worker.pipeline import orchestrator
from worker.pipeline.reliability import ReliabilityCheckFailed
from worker.pipeline.types import PipelineInput, PipelineResult

log = logging.getLogger("local_worker")

RunPipeline = Callable[[PipelineInput, Path, Path, int, Callable[[str], None]], PipelineResult]


class JobLost(Exception):
    """Le serveur a repris la demande à cet agent (verrou expiré ou agent désinscrit)."""


class StopRequested(Exception):
    """Arrêt demandé par l'utilisateur pendant le traitement d'une demande."""


class AgentUnknown(Exception):
    """Le serveur ne connaît plus cet agent (base réinitialisée, agent désinscrit)."""


class ServerClient:
    def __init__(self, server: str, password: str) -> None:
        self.server = server.rstrip("/")
        self.password = password
        self.session = requests.Session()
        self._login_lock = threading.Lock()

    def login(self) -> None:
        with self._login_lock:
            local_import.login(self.session, self.server, self.password)

    def _call(self, method: str, path: str, **kwargs) -> requests.Response:
        kwargs.setdefault("timeout", 30)
        url = f"{self.server}/api/admin/local-agents{path}"
        response = self.session.request(method, url, **kwargs)
        if response.status_code == 401:
            self.login()
            response = self.session.request(method, url, **kwargs)
        return response

    def register(self, agent_id: str, name: str) -> None:
        self._call("POST", "/register", json={"id": agent_id, "name": name}).raise_for_status()

    def heartbeat(self, agent_id: str) -> bool:
        response = self._call("PUT", f"/{agent_id}/heartbeat")
        if response.status_code == 404:
            return False
        response.raise_for_status()
        return True

    def unregister(self, agent_id: str) -> None:
        self._call("POST", f"/{agent_id}/unregister").raise_for_status()

    def claim_next(self, agent_id: str) -> dict | None:
        response = self._call("POST", f"/{agent_id}/claim-next")
        if response.status_code == 204:
            return None
        if response.status_code == 404:
            raise AgentUnknown
        response.raise_for_status()
        return response.json()

    def renew_lock(self, agent_id: str, job_id: int) -> None:
        response = self._call("PUT", f"/{agent_id}/jobs/{job_id}/renew-lock")
        if response.status_code in (404, 409):
            raise JobLost(job_id)
        response.raise_for_status()

    def fail(self, agent_id: str, job_id: int, message: str) -> None:
        response = self._call(
            "PUT", f"/{agent_id}/jobs/{job_id}/fail", json={"error_message": message[:2000]}
        )
        if response.status_code not in (404, 409):
            response.raise_for_status()

    def to_check(self, agent_id: str, job_id: int, message: str) -> None:
        response = self._call(
            "PUT", f"/{agent_id}/jobs/{job_id}/to-check", json={"error_message": message[:2000]}
        )
        if response.status_code not in (404, 409):
            response.raise_for_status()

    def upload(self, bundle: Path, job_id: int) -> dict:
        return local_import.post_bundle(self.session, self.server, bundle, job_id)


def default_pipeline() -> RunPipeline:
    def run(pipeline_input, work_root, library_dir, torch_threads, on_step):
        return orchestrator.run(
            pipeline_input,
            work_root=work_root,
            library_dir=library_dir,
            torch_threads=torch_threads,
            on_step=on_step,
        )

    return run


class Agent:
    def __init__(
        self,
        client: ServerClient,
        name: str,
        run_pipeline: RunPipeline,
        *,
        agent_id: str | None = None,
        poll_seconds: float = 5.0,
        heartbeat_seconds: float = 10.0,
        torch_threads: int = 1,
        stop: threading.Event | None = None,
    ) -> None:
        self.client = client
        self.agent_id = agent_id or str(uuid.uuid4())
        self.name = name
        self.run_pipeline = run_pipeline
        self.poll_seconds = poll_seconds
        self.heartbeat_seconds = heartbeat_seconds
        self.torch_threads = torch_threads
        self.stop = stop or threading.Event()

    def register(self) -> None:
        self.client.register(self.agent_id, self.name)
        log.info("Agent %s enregistré sous le nom « %s »", self.agent_id, self.name)

    def _heartbeat_loop(self) -> None:
        while not self.stop.wait(self.heartbeat_seconds):
            try:
                if not self.client.heartbeat(self.agent_id):
                    log.warning("Agent inconnu du serveur, nouvel enregistrement")
                    self.register()
            except Exception as error:
                log.warning("Signe de vie non envoyé : %s", error)

    def process(self, job: dict) -> None:
        job_id = job["id"]
        reference = job.get("youtube_url") or f"{job.get('artist')} : {job.get('title')}"
        log.info("Demande %s prise en charge (%s)", job_id, reference)

        def on_step(step: str) -> None:
            if self.stop.is_set():
                raise StopRequested
            log.info("Demande %s, étape %s", job_id, step)
            try:
                self.client.renew_lock(self.agent_id, job_id)
            except requests.RequestException as error:
                # Le signe de vie prolonge aussi le verrou : une coupure brève n'est pas fatale.
                log.warning("Verrou non renouvelé : %s", error)

        pipeline_input = PipelineInput(
            job_id=job_id,
            youtube_url=job.get("youtube_url"),
            artist=job.get("artist"),
            title=job.get("title"),
            bypass_reliability_check=bool(job.get("bypass_reliability_check", False)),
        )
        try:
            with tempfile.TemporaryDirectory(prefix="karaoke-agent-") as scratch:
                work_root, library_dir = Path(scratch, "work"), Path(scratch, "library")
                work_root.mkdir()
                library_dir.mkdir()
                result = self.run_pipeline(
                    pipeline_input, work_root, library_dir, self.torch_threads, on_step
                )
                bundle = local_import.build_bundle(result, library_dir, Path(scratch, "bundle.zip"))
                track = self.client.upload(bundle, job_id)
        except JobLost:
            log.warning("Demande %s reprise par le serveur, abandon", job_id)
        except StopRequested:
            log.info("Arrêt demandé : la demande %s retourne dans la file", job_id)
        except ReliabilityCheckFailed as error:
            log.warning("Demande %s à vérifier : %s", job_id, error)
            self._report_to_check(job_id, str(error))
        except Exception as error:
            if self.stop.is_set():
                log.info("Arrêt demandé : la demande %s retourne dans la file", job_id)
                return
            log.exception("Demande %s en échec", job_id)
            self._report_failure(job_id, f"{type(error).__name__}: {error}")
        else:
            log.info("Demande %s terminée : piste %s (%s)", job_id, track["id"], track["status"])

    def _report_failure(self, job_id: int, message: str) -> None:
        try:
            self.client.fail(self.agent_id, job_id, message)
        except Exception as error:
            log.warning("Échec de la demande %s non signalé : %s", job_id, error)

    def _report_to_check(self, job_id: int, message: str) -> None:
        try:
            self.client.to_check(self.agent_id, job_id, message)
        except Exception as error:
            log.warning("Demande %s à vérifier non signalée : %s", job_id, error)

    def run(self) -> None:
        self.register()
        heartbeat = threading.Thread(target=self._heartbeat_loop, name="heartbeat", daemon=True)
        heartbeat.start()
        try:
            while not self.stop.is_set():
                try:
                    job = self.client.claim_next(self.agent_id)
                except AgentUnknown:
                    self.register()
                    continue
                except Exception as error:
                    log.warning("Serveur injoignable : %s", error)
                    self.stop.wait(self.poll_seconds)
                    continue
                if job is None:
                    self.stop.wait(self.poll_seconds)
                    continue
                self.process(job)
        finally:
            self.stop.set()
            heartbeat.join()
            try:
                self.client.unregister(self.agent_id)
                log.info("Agent désenregistré")
            except Exception as error:
                log.warning("Désenregistrement impossible : %s", error)


def install_signal_handlers(stop: threading.Event) -> None:
    def handler(signum, _frame) -> None:
        if stop.is_set():
            raise KeyboardInterrupt
        stop.set()
        print("Arrêt demandé, fin de l'étape en cours (Ctrl+C à nouveau pour forcer).", file=sys.stderr)

    signal.signal(signal.SIGINT, handler)
    signal.signal(signal.SIGTERM, handler)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Agent local de traitement des demandes de chansons.")
    parser.add_argument("--server", required=True, help="Adresse du serveur, par exemple https://karaoke.example.org")
    parser.add_argument("--name", help="Nom affiché dans l'administration (par défaut : nom de la machine)")
    parser.add_argument("--poll-seconds", type=float, default=5.0, help="Attente quand la file est vide")
    parser.add_argument("--threads", type=int, default=os.cpu_count() or 1, help="Threads de calcul pour Demucs")
    args = parser.parse_args(argv)

    password = os.environ.get("ADMIN_PASSWORD")
    if not password:
        print("La variable d'environnement ADMIN_PASSWORD est requise.", file=sys.stderr)
        return 2

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    client = ServerClient(args.server, password)
    try:
        client.login()
    except local_import.ServerRefused as refusal:
        print(refusal, file=sys.stderr)
        return 1
    except requests.RequestException as error:
        print(f"Serveur injoignable : {error}", file=sys.stderr)
        return 1

    agent_id = str(uuid.uuid4())
    stop = threading.Event()
    agent = Agent(
        client,
        args.name or f"{socket.gethostname()}-{agent_id[:4]}",
        default_pipeline(),
        agent_id=agent_id,
        poll_seconds=args.poll_seconds,
        torch_threads=args.threads,
        stop=stop,
    )
    install_signal_handlers(stop)
    try:
        agent.run()
    except KeyboardInterrupt:
        pass
    except requests.RequestException as error:
        print(f"Serveur injoignable : {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
