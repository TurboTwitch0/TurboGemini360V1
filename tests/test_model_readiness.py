import json
import sys
import unittest
from types import ModuleType
from unittest.mock import patch

import httpx

# Importing pyautogui otherwise initializes the display on headless machines.
with patch.dict(sys.modules, {"pyautogui": ModuleType("pyautogui")}):
    from src.turbogemini360 import agent, model_readiness


class ModelReadinessTests(unittest.IsolatedAsyncioTestCase):
    async def check(self, reply, model="test-vision", address="http://127.0.0.1:11434"):
        requests = []
        client_type = httpx.AsyncClient

        def respond(request):
            requests.append(request)
            if isinstance(reply, Exception):
                raise reply
            return reply

        def create_client(**options):
            self.assertFalse(options["trust_env"])
            self.assertFalse(options["follow_redirects"])
            self.assertEqual(options["timeout"], 3.0)
            return client_type(transport=httpx.MockTransport(respond), **options)

        with patch.object(agent, "OLLAMA_URL", address), patch.object(
            model_readiness.httpx, "AsyncClient", side_effect=create_client
        ):
            result = await model_readiness.check_model_readiness(model)
        return result, requests

    async def test_ready_checks_only_local_metadata(self):
        result, requests = await self.check(
            httpx.Response(200, json={"capabilities": ["completion", "vision"]})
        )
        self.assertEqual(result["status"], "ready")
        self.assertEqual(result["model"], "test-vision")
        self.assertEqual(len(requests), 1)
        request = requests[0]
        self.assertEqual((request.method, str(request.url)), ("POST", "http://127.0.0.1:11434/api/show"))
        self.assertEqual(json.loads(request.content), {"model": "test-vision"})

    async def test_rejection_messages_have_specific_statuses(self):
        cases = [
            (httpx.Response(404, json={"error": "missing"}), "missing"),
            (httpx.Response(200, json={"capabilities": ["completion"]}), "invalid"),
            (httpx.Response(200, json={"remote_model": "cloud", "capabilities": ["vision"]}), "invalid"),
            (httpx.Response(500), "unreachable"),
            (httpx.Response(307, headers={"Location": "https://example.org/"}), "unreachable"),
            (httpx.Response(200, text="unexpected"), "unreachable"),
            (httpx.ConnectError("refused"), "unreachable"),
            (httpx.ReadTimeout("timed out"), "unreachable"),
        ]
        for reply, status in cases:
            with self.subTest(reply=reply):
                result, requests = await self.check(reply)
                self.assertEqual(result["status"], status)
                self.assertTrue(result["message"])
                self.assertEqual(len(requests), 1)

    async def test_invalid_targets_never_make_a_request(self):
        for address, model in [
            ("https://example.org", "test-vision"),
            ("http://localhost:11434", " "),
            ("http://localhost:11434", "test:cloud"),
        ]:
            with self.subTest(address=address, model=model):
                result, requests = await self.check(httpx.Response(500), model, address)
                self.assertEqual(result["status"], "invalid")
                self.assertEqual(requests, [])
