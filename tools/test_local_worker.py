import json
import os
import signal
import subprocess
import sys
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from app.models import TrackStatus  # noqa: E402
import local_worker  # noqa: E402
from worker.pipeline.reliability import ReliabilityCheckFailed  # noqa: E402
from worker.pipeline.types import PipelineResult  # noqa: E402

PASSWORD = "mot-de-passe-de-test"
STEPS = ("download", "normalize", "separate", "lyrics")


class FakeState:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.calls: list[tuple[str, str, bytes]] = []
        self.jobs: list[dict] = []
        self.known_agents: set[str] = set()
        self.renew_status = 200
        self.upload_status = 201
        self.expire_session_once = False
        self.logins = 0

    def paths(self, method: str | None = None) -> list[str]:
        with self.lock:
            return [p for m, p, _ in self.calls if method in (None, m)]

    def bodies(self, suffix: str) -> list[bytes]:
        with self.lock:
            return [b for _, p, b in self.calls if p.endswith(suffix)]


def make_handler(state: FakeState):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args) -> None:
            pass

        def _reply(self, status: int, body: dict | None = None) -> None:
            payload = json.dumps(body).encode() if body is not None else b""
            self.send_response(status)
            self.send_header("Content-Length", str(len(payload)))
            if payload:
                self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(payload)

        def _handle(self) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length) if length else b""
            path = self.path
            prefix = "/api/admin/local-agents/"
            with state.lock:
                state.calls.append((self.command, path, body))

                if path == "/api/admin/login":
                    state.logins += 1
                    ok = json.loads(body)["password"] == PASSWORD
                    return self._reply(200 if ok else 401, {"role": "admin"} if ok else None)
                if state.expire_session_once and path.endswith("/heartbeat"):
                    state.expire_session_once = False
                    return self._reply(401)
                if path == "/api/admin/local-agents/register":
                    state.known_agents.add(json.loads(body)["id"])
                    return self._reply(200, {})
                if path == "/api/admin/library/upload":
                    return self._reply(state.upload_status, {"id": 1, "status": "ready"})
                if not path.startswith(prefix):
                    return self._reply(404)

                agent_id, _, rest = path[len(prefix):].partition("/")
                if agent_id not in state.known_agents and not rest.startswith("unregister"):
                    return self._reply(404)
                if rest == "heartbeat":
                    return self._reply(200, {})
                if rest == "unregister":
                    state.known_agents.discard(agent_id)
                    return self._reply(204)
                if rest == "claim-next":
                    return self._reply(200, state.jobs.pop(0)) if state.jobs else self._reply(204)
                if rest.endswith("/renew-lock"):
                    return self._reply(state.renew_status, {})
                if rest.endswith("/fail"):
                    return self._reply(200, {})
                if rest.endswith("/to-check"):
                    return self._reply(200, {})
                return self._reply(404)

        do_GET = do_POST = do_PUT = _handle

    return Handler


def job(job_id: int, **fields) -> dict:
    return {"id": job_id, "youtube_url": None, "artist": "Artiste", "title": f"Titre {job_id}", **fields}


def fake_pipeline(pipeline_input, work_root, library_dir, torch_threads, on_step) -> PipelineResult:
    for step in STEPS:
        on_step(step)
    directory = library_dir / "artiste" / "titre"
    directory.mkdir(parents=True)
    (directory / "vocal.opus").write_bytes(b"voix")
    (directory / "instrumental.opus").write_bytes(b"musique")
    (directory / "lyrics.lrc").write_text("[00:01.00] Ligne", encoding="utf-8")
    return PipelineResult(
        artist="Artiste", title=pipeline_input.title, duration_seconds=3.0,
        vocal_path="artiste/titre/vocal.opus",
        instrumental_path="artiste/titre/instrumental.opus",
        lyrics_path="artiste/titre/lyrics.lrc",
        status=TrackStatus.READY,
    )


class AgentTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.state = FakeState()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.state))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.stop = threading.Event()
        self.thread: threading.Thread | None = None

    def make_agent(self, pipeline=fake_pipeline, **options) -> local_worker.Agent:
        options.setdefault("poll_seconds", 0.05)
        options.setdefault("heartbeat_seconds", 0.05)
        client = local_worker.ServerClient(self.url, PASSWORD)
        client.login()
        return local_worker.Agent(client, "portable-test", pipeline, stop=self.stop, **options)

    def start(self, agent: local_worker.Agent) -> None:
        self.thread = threading.Thread(target=agent.run, daemon=True)
        self.thread.start()
        self.addCleanup(self.finish)

    def finish(self) -> None:
        self.stop.set()
        if self.thread is not None:
            self.thread.join(timeout=10)

    def wait_for(self, condition, timeout: float = 10.0) -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if condition():
                return
            time.sleep(0.01)
        self.fail(f"condition non atteinte, appels : {self.state.calls}")

    def count(self, suffix: str) -> int:
        return sum(1 for path in self.state.paths() if path.endswith(suffix))


class RegistrationTests(AgentTestCase):
    def test_registers_then_beats_then_unregisters_on_stop(self) -> None:
        agent = self.make_agent()
        self.start(agent)

        self.wait_for(lambda: self.count("/heartbeat") >= 2)
        self.finish()

        paths = self.state.paths()
        register = [i for i, p in enumerate(paths) if p.endswith("/register")]
        unregister = [i for i, p in enumerate(paths) if p.endswith("/unregister")]
        beats = [i for i, p in enumerate(paths) if p.endswith("/heartbeat")]
        self.assertEqual(len(register), 1)
        self.assertEqual(len(unregister), 1)
        self.assertLess(register[0], min(beats))
        self.assertGreater(unregister[0], max(beats))
        registered = json.loads(self.state.bodies("/register")[0])
        self.assertEqual(registered, {"id": agent.agent_id, "name": "portable-test"})
        self.assertNotIn(agent.agent_id, self.state.known_agents)

    def test_idle_agent_sleeps_between_polls(self) -> None:
        self.start(self.make_agent(poll_seconds=0.2, heartbeat_seconds=10))

        self.wait_for(lambda: self.count("/claim-next") >= 1)
        time.sleep(0.5)

        self.assertLessEqual(self.count("/claim-next"), 5)
        self.assertEqual(self.count("/upload"), 0)

    def test_heartbeat_404_registers_again(self) -> None:
        agent = self.make_agent(poll_seconds=5)
        self.start(agent)
        self.wait_for(lambda: self.count("/heartbeat") >= 1)

        self.state.known_agents.clear()

        self.wait_for(lambda: self.count("/register") >= 2)

    def test_session_expiry_triggers_a_new_login(self) -> None:
        self.state.expire_session_once = True
        self.start(self.make_agent(poll_seconds=5))

        self.wait_for(lambda: self.state.logins >= 2)
        self.wait_for(lambda: self.count("/heartbeat") >= 2)


class JobTests(AgentTestCase):
    def test_a_job_is_processed_renewed_and_uploaded(self) -> None:
        self.state.jobs.append(job(12))
        self.start(self.make_agent())

        self.wait_for(lambda: self.count("/upload") == 1)
        self.wait_for(lambda: self.count("/claim-next") >= 2)

        renewals = [p for p in self.state.paths("PUT") if p.endswith("/12/renew-lock")]
        self.assertEqual(len(renewals), len(STEPS))
        upload = self.state.bodies("/library/upload")[0]
        self.assertIn(b'name="job_id"\r\n\r\n12\r\n', upload)
        self.assertIn(b"vocal.opus", upload)
        self.assertIn(b"metadata.json", upload)
        self.assertEqual(self.count("/fail"), 0)

    def test_jobs_are_taken_one_after_the_other(self) -> None:
        self.state.jobs.extend([job(1), job(2)])
        self.start(self.make_agent())

        self.wait_for(lambda: self.count("/upload") == 2)

        uploads = self.state.bodies("/library/upload")
        self.assertIn(b'\r\n\r\n1\r\n', uploads[0])
        self.assertIn(b'\r\n\r\n2\r\n', uploads[1])

    def test_pipeline_error_reports_failure_and_the_loop_goes_on(self) -> None:
        self.state.jobs.extend([job(1), job(2)])

        def flaky(pipeline_input, work_root, library_dir, torch_threads, on_step):
            if pipeline_input.job_id == 1:
                on_step("download")
                raise RuntimeError("yt-dlp : HTTP 403")
            return fake_pipeline(pipeline_input, work_root, library_dir, torch_threads, on_step)

        self.start(self.make_agent(pipeline=flaky))

        self.wait_for(lambda: self.count("/upload") == 1)

        failures = [p for p in self.state.paths("PUT") if p.endswith("/1/fail")]
        self.assertEqual(len(failures), 1)
        self.assertIn("RuntimeError: yt-dlp : HTTP 403", json.loads(self.state.bodies("/1/fail")[0])["error_message"])
        self.assertIn(b'\r\n\r\n2\r\n', self.state.bodies("/library/upload")[0])
        self.assertTrue(self.thread.is_alive())

    def test_reliability_check_failure_reports_to_check_not_failure(self) -> None:
        self.state.jobs.extend([job(1), job(2)])

        def unreliable(pipeline_input, work_root, library_dir, torch_threads, on_step):
            if pipeline_input.job_id == 1:
                on_step("download")
                raise ReliabilityCheckFailed("durée hors de la fourchette 2-8 minutes")
            return fake_pipeline(pipeline_input, work_root, library_dir, torch_threads, on_step)

        self.start(self.make_agent(pipeline=unreliable))

        self.wait_for(lambda: self.count("/upload") == 1)

        self.assertEqual(self.count("/fail"), 0)
        to_check = [p for p in self.state.paths("PUT") if p.endswith("/1/to-check")]
        self.assertEqual(len(to_check), 1)
        message = json.loads(self.state.bodies("/1/to-check")[0])["error_message"]
        self.assertIn("durée hors de la fourchette", message)
        self.assertIn(b'\r\n\r\n2\r\n', self.state.bodies("/library/upload")[0])
        self.assertTrue(self.thread.is_alive())

    def test_refused_upload_reports_failure(self) -> None:
        self.state.jobs.append(job(5))
        self.state.upload_status = 409
        self.start(self.make_agent())

        self.wait_for(lambda: self.count("/5/fail") == 1)

        message = json.loads(self.state.bodies("/5/fail")[0])["error_message"]
        self.assertIn("Envoi refusé (409)", message)

    def test_a_lost_job_is_abandoned_without_failure_or_upload(self) -> None:
        self.state.jobs.append(job(8))
        self.state.renew_status = 409
        self.start(self.make_agent())

        self.wait_for(lambda: self.count("/8/renew-lock") >= 1)
        self.wait_for(lambda: self.count("/claim-next") >= 2)

        self.assertEqual(self.count("/fail"), 0)
        self.assertEqual(self.count("/upload"), 0)

    def test_stop_during_a_job_does_not_fail_it(self) -> None:
        self.state.jobs.append(job(3))
        in_step = threading.Event()

        def slow(pipeline_input, work_root, library_dir, torch_threads, on_step):
            on_step("download")
            in_step.set()
            self.stop.wait(5)
            on_step("normalize")
            self.fail("l'étape suivante ne doit pas démarrer après l'arrêt")

        self.start(self.make_agent(pipeline=slow))
        self.assertTrue(in_step.wait(10))

        self.stop.set()
        self.thread.join(timeout=10)

        self.assertFalse(self.thread.is_alive())
        self.assertEqual(self.count("/fail"), 0)
        self.assertEqual(self.count("/upload"), 0)
        self.assertEqual(self.count("/unregister"), 1)


class SignalTests(AgentTestCase):
    def test_sigint_stops_the_agent_and_unregisters_it(self) -> None:
        previous = {s: signal.getsignal(s) for s in (signal.SIGINT, signal.SIGTERM)}
        self.addCleanup(lambda: [signal.signal(s, h) for s, h in previous.items()])
        local_worker.install_signal_handlers(self.stop)
        agent = self.make_agent()
        self.start(agent)
        self.wait_for(lambda: self.count("/claim-next") >= 1)

        os.kill(os.getpid(), signal.SIGINT)
        self.thread.join(timeout=10)

        self.assertFalse(self.thread.is_alive())
        self.assertEqual(self.count("/unregister"), 1)
        self.assertNotIn(agent.agent_id, self.state.known_agents)

    def test_second_signal_forces_the_exit(self) -> None:
        stop = threading.Event()
        previous = signal.getsignal(signal.SIGINT)
        self.addCleanup(lambda: signal.signal(signal.SIGINT, previous))
        local_worker.install_signal_handlers(stop)

        os.kill(os.getpid(), signal.SIGINT)
        self.assertTrue(stop.is_set())
        with self.assertRaises(KeyboardInterrupt):
            os.kill(os.getpid(), signal.SIGINT)
            time.sleep(1)


class CommandLineTests(unittest.TestCase):
    def run_script(self, *args, env=None):
        script = Path(local_worker.__file__)
        return subprocess.run(
            [sys.executable, str(script), *args], capture_output=True, text=True,
            env={"PATH": "/usr/bin:/bin", "PYTHONPATH": os.environ.get("PYTHONPATH", ""), **(env or {})},
        )

    def test_requires_a_server(self) -> None:
        completed = self.run_script()
        self.assertEqual(completed.returncode, 2)
        self.assertIn("--server", completed.stderr)

    def test_requires_the_password_in_the_environment(self) -> None:
        completed = self.run_script("--server", "http://127.0.0.1:1")
        self.assertEqual(completed.returncode, 2)
        self.assertIn("ADMIN_PASSWORD", completed.stderr)

    def test_wrong_password_is_reported(self) -> None:
        state = FakeState()
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(state))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        completed = self.run_script(
            "--server", f"http://127.0.0.1:{server.server_address[1]}",
            env={"ADMIN_PASSWORD": "mauvais"},
        )

        self.assertEqual(completed.returncode, 1)
        self.assertIn("refusé", completed.stderr)
        self.assertNotIn("mauvais", completed.stderr)
        self.assertEqual([p for _, p, _ in state.calls], ["/api/admin/login"])

    def test_unreachable_server_is_reported(self) -> None:
        completed = self.run_script("--server", "http://127.0.0.1:1", env={"ADMIN_PASSWORD": "x"})
        self.assertEqual(completed.returncode, 1)
        self.assertIn("injoignable", completed.stderr)


if __name__ == "__main__":
    unittest.main()
