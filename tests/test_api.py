import io
import json
import socket
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import uvicorn
from agent.llm import FakeLLM
from app.main import create_app
from app.release import load, verify
from scripts.api_smoke import request
from scripts.release_gate import check


class ApiTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.stream = io.StringIO()
        ctx = redirect_stdout(self.stream)
        ctx.__enter__()
        self.addCleanup(ctx.__exit__, None, None, None)
        app = create_app(lambda *args: self.model(*args), str(Path(tmp.name) / "shop.db"))
        sock = socket.socket()
        self.addCleanup(sock.close)
        sock.bind(("127.0.0.1", 0))
        self.url = "http://127.0.0.1:" + str(sock.getsockname()[1])
        server = uvicorn.Server(uvicorn.Config(app, log_level="error", access_log=False))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()

        def stop():
            server.should_exit = True
            thread.join(5)

        self.addCleanup(stop)
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.03)
        self.assertTrue(server.started)

    def test_contract(self):
        self.assertEqual(request(self.url, "/health"), {"status": "ok"})
        self.assertEqual(request(self.url, "/version"), load()[0])
        self.model = FakeLLM()
        for data in [
            {},
            {"message": " "},
            {"message": "x" * 4001},
            {"message": "OK", "email": "no"},
            {"message": "hi", "unexpected": True},
        ]:
            request(self.url, "/ask", data, 422)
        self.assertFalse(self.model.history)

    def test_model_timeout(self):
        def unavailable(*args):
            raise TimeoutError("secret")

        self.model = unavailable
        result = request(self.url, "/ask", {"message": "hello"}, 503)
        self.assertNotIn("secret", str(result))

    def test_persistence_and_logs(self):
        def call(name):
            return {
                "role": "assistant",
                "tool_calls": [
                    {"id": "x", "function": {"name": name, "arguments": '{"order_id":"A-107"}'}}
                ],
            }

        done = {"role": "assistant", "content": "готово"}
        self.model = FakeLLM(call("create_refund"), done, call("get_order"), done)
        payload = {"message": "Верните деньги за A-107", "email": "anna.belova@example.com"}
        first = request(self.url, "/ask", payload)
        self.assertIn("7920", first["answer"])
        second = request(self.url, "/ask", dict(payload, message="Статус A-107"))
        self.assertNotEqual(first["request_id"], second["request_id"])
        self.assertEqual(json.loads(self.model.history[-1][-1]["content"])["status"], "refunded")
        logs = self.stream.getvalue()
        self.assertNotIn(payload["email"], logs)
        self.assertNotIn("A-107", logs)
        records = [json.loads(line) for line in logs.splitlines() if line.startswith("{")]
        self.assertEqual(records[0]["request_id"], first["request_id"])
        self.assertEqual(records[0]["tools"], ["create_refund"])
        self.assertEqual(records[0]["tokens"], 20)


class GateTest(unittest.TestCase):
    def test_mismatch(self):
        release = load()[0]
        bundle = json.loads(Path("serving.json").read_text(encoding="utf8"))
        bundle["spec"]["prompt"] += "edited"
        with self.assertRaises(RuntimeError):
            verify(release, bundle)

    def test_candidates(self):
        active = load()[0]["version"]
        self.assertIn(active, ("v2", "v2.2"))
        self.assertTrue(check(active))
        for version in ["v1", "v2.1", "v3_bad"]:
            self.assertFalse(check(version))
