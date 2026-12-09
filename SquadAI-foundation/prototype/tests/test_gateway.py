"""Integration tests use a simulated OpenAI-compatible inference server."""

import asyncio
from contextlib import closing
import os
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from gateway.main import create_app


WORKER = {"Authorization": "Bearer worker-secret"}
CHAT = {"Authorization": "Bearer chat-secret"}


def node(node_id="gpu-1", status="online", ip="192.168.1.101"):
    return {"node_id": node_id, "name": "RX 9070 XT", "gpu_model": "RX 9070 XT",
            "endpoint_url": f"http://{ip}:8080", "status": status}


class GatewayTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name) / "test.sqlite3"
        self.calls = []
        self.fail = False
        self.slow = False
        self.env = patch.dict(os.environ, {"LLM_MODEL": "", "LLM_API_KEY": "", "INFERENCE_TIMEOUT_SECONDS": "2"})
        self.env.start()
        self.addCleanup(self.env.stop)

        async def upstream(request):
            import json
            if request.url.path == "/v1/models":
                return httpx.Response(200, json={"data": [{"id": "test-model"}]})
            self.calls.append(json.loads(request.content))
            if self.slow:
                await asyncio.sleep(.2)
            if self.fail:
                return httpx.Response(500, json={"error": "Simulated inference failure"})
            return httpx.Response(200, json={"choices": [{"message": {"content": "Test reply"}}]})

        self.app = create_app(self.db, "worker-secret", "chat-secret", ["192.168.1.101", "192.168.1.102"], httpx.MockTransport(upstream))
        self.client = TestClient(self.app)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)

    def create(self):
        response = self.client.post("/api/chats", headers=CHAT)
        self.assertEqual(response.status_code, 201)
        return response.json()["id"]

    def beat(self, **kwargs):
        response = self.client.post("/api/nodes/heartbeat", json=node(**kwargs), headers=WORKER)
        self.assertEqual(response.status_code, 200, response.text)

    def send(self, chat, **body):
        return self.client.post(f"/api/chats/{chat}/message", headers=CHAT, json=body)

    def history(self, chat):
        return self.client.get(f"/api/chats/{chat}/messages", headers=CHAT).json()

    def test_static_and_authentication(self):
        self.assertIn("SquadAI", self.client.get("/").text)
        self.assertEqual(self.client.get("/app.js").status_code, 200)
        self.assertEqual(self.client.get("/api/chats").status_code, 401)
        self.assertEqual(self.client.post("/api/nodes/heartbeat", json=node(), headers=CHAT).status_code, 401)
        self.assertEqual(self.client.post("/api/nodes/heartbeat", json=node(ip="192.168.1.99"), headers=WORKER).status_code, 403)
        malicious = node(); malicious["endpoint_url"] = "http://192.168.1.101:8080/path"
        self.assertEqual(self.client.post("/api/nodes/heartbeat", json=malicious, headers=WORKER).status_code, 422)

    def test_heartbeat_expiration_and_update(self):
        self.beat(status="in_game")
        self.assertEqual(self.client.get("/api/nodes", headers=CHAT).json()[0]["status"], "in_game")
        with closing(sqlite3.connect(self.db)) as db:
            db.execute("UPDATE nodes SET last_seen=?", ((datetime.now(timezone.utc) - timedelta(seconds=31)).isoformat(),))
            db.commit()
        self.assertEqual(self.client.get("/api/nodes", headers=CHAT).json()[0]["status"], "offline")
        self.beat()
        self.assertEqual(self.client.get("/api/nodes", headers=CHAT).json()[0]["status"], "online")

    def test_full_chat_history_title_and_delete(self):
        self.beat()
        chat = self.create()
        reply = self.send(chat, content="First message")
        self.assertEqual(reply.status_code, 200, reply.text)
        self.assertEqual(reply.json()["assistant_message"]["node_name"], "RX 9070 XT")
        self.assertEqual(self.send(chat, content="Follow up").status_code, 200)
        self.assertEqual([m["role"] for m in self.calls[-1]["messages"]], ["user", "assistant", "user"])
        self.assertEqual(self.calls[-1]["model"], "test-model")
        self.assertEqual(self.client.get("/api/chats", headers=CHAT).json()[0]["title"], "First message")
        self.assertEqual(len(self.history(chat)), 4)
        self.assertEqual(self.client.delete(f"/api/chats/{chat}", headers=CHAT).status_code, 204)
        self.assertEqual(self.client.get(f"/api/chats/{chat}/messages", headers=CHAT).status_code, 404)
        with closing(sqlite3.connect(self.db)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM messages").fetchone()[0], 0)

    def test_no_gpu_and_retry_without_duplicate(self):
        self.beat(status="in_game")
        chat = self.create()
        response = self.send(chat, content="Remember me")
        self.assertEqual(response.status_code, 503)
        self.assertIn("In Game or Offline", response.json()["detail"])
        self.assertEqual(len(self.history(chat)), 1)
        self.assertEqual(self.send(chat, content="Another message").status_code, 409)
        self.beat()
        self.assertEqual(self.send(chat, retry=True).status_code, 200)
        self.assertEqual(len(self.history(chat)), 2)
        self.assertEqual(self.send(chat, retry=True).status_code, 409)

    def test_upstream_error_releases_reservation(self):
        self.beat()
        chat = self.create(); self.fail = True
        self.assertEqual(self.send(chat, content="Try again").status_code, 502)
        self.assertFalse(self.client.get("/api/nodes", headers=CHAT).json()[0]["busy"])
        self.fail = False
        self.assertEqual(self.send(chat, retry=True).status_code, 200)

    def test_concurrent_requests_reserve_one_gpu(self):
        self.beat(); self.slow = True
        first, second = self.create(), self.create()
        async def concurrent():
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app), base_url="http://test", headers=CHAT) as client:
                task = asyncio.create_task(client.post(f"/api/chats/{first}/message", json={"content": "First"}))
                for _ in range(100):
                    if self.calls:
                        break
                    await asyncio.sleep(.005)
                self.assertTrue(self.calls)
                self.assertEqual((await client.post(f"/api/chats/{first}/message", json={"content": "Overlap"})).status_code, 409)
                self.assertEqual((await client.delete(f"/api/chats/{first}")).status_code, 409)
                response = await client.post(f"/api/chats/{second}/message", json={"content": "Second"})
                self.assertEqual(response.status_code, 503)
                self.assertEqual((await task).status_code, 200)
        self.client.portal.call(concurrent)
        self.assertEqual(len(self.history(first)), 2)
        self.assertEqual(len(self.history(second)), 1)

    def test_round_robin_and_invalid_input(self):
        self.beat(); self.beat(node_id="gpu-2", ip="192.168.1.102")
        chat = self.create()
        self.assertEqual(self.send(chat, content=" ").status_code, 422)
        for content in ["One", "Two"]:
            self.assertEqual(self.send(chat, content=content).status_code, 200)
        self.assertEqual(len(self.history(chat)), 4)
        self.assertEqual(len(self.app.state.last_assigned), 2)

    def test_persistence_after_restart(self):
        self.beat(); chat = self.create(); self.send(chat, content="Persist")
        another = create_app(self.db, "worker-secret", "chat-secret", ["192.168.1.101"])
        with TestClient(another) as client:
            self.assertEqual(len(client.get(f"/api/chats/{chat}/messages", headers=CHAT).json()), 2)


if __name__ == "__main__":
    unittest.main()
