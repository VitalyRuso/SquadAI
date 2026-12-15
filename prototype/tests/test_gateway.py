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
        self.hosts = []
        self.fail = False
        self.slow = False
        self.models = ["test-model"]
        self.env = patch.dict(os.environ, {"LLM_MODEL": "", "LLM_API_KEY": "", "INFERENCE_TIMEOUT_SECONDS": "2",
                                          "CONTEXT_TOKENS": "0", "ALLOWED_HTTP_HOSTS": "*", "CHAT_USERS": "{}",
                                          "NODE_CREDENTIALS_FILE": ""})
        self.env.start()
        self.addCleanup(self.env.stop)

        async def upstream(request):
            import json
            if request.url.path == "/v1/models":
                return httpx.Response(200, json={"data": [{"id": model} for model in self.models]})
            self.hosts.append(request.url.host)
            self.calls.append(json.loads(request.content))
            if self.slow:
                await asyncio.sleep(.2)
            if self.fail:
                return httpx.Response(500, json={"error": "Simulated inference failure"})
            return httpx.Response(200, json={"usage": {"completion_tokens": 9}, "choices": [{"message": {"content": "Test reply"}}]})

        self.transport = httpx.MockTransport(upstream)
        self.app = create_app(self.db, "worker-secret", "chat-secret", ["192.168.1.101", "192.168.1.102"], self.transport)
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
        self.assertEqual(reply.json()["assistant_message"]["model_name"], "test-model")
        self.assertEqual(self.send(chat, content="Follow up").status_code, 200)
        self.assertEqual([m["role"] for m in self.calls[-1]["messages"]], ["system", "user", "assistant", "user"])
        self.assertIn("no tools", self.calls[-1]["messages"][0]["content"])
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

    def test_monitor_samples_counts_and_legacy_worker(self):
        metrics = {"cpu": 22.5, "gpu": 0, "ram_total": 16000, "ram_used": 2400}
        def report(sample):
            return self.client.post("/api/nodes/heartbeat", json={**node(), "metrics": sample}, headers=WORKER)
        for bad in ({"gpu": 101}, {"cpu": "12"}, {"vram_used": 9, "vram_total": 2}, {"process": "private"}):
            self.assertEqual(report(bad).status_code, 422)
        self.assertEqual(report(metrics).status_code, 200)
        def read():
            return self.client.get("/api/nodes", headers=CHAT).json()[0]
        self.assertEqual(read()["metrics"]["gpu"], 0)
        self.assertEqual(read()["responses"], 0)
        self.slow = True  # Simulate a reply longer than Windows' monotonic clock resolution.
        chat = self.create()
        answer = self.send(chat, content="Hi").json()["assistant_message"]
        self.assertEqual(answer["gpu_model"], node()["gpu_model"])
        self.assertGreater(read()["last_tps"], 0)
        self.client.delete(f"/api/chats/{chat}", headers=CHAT)
        self.beat()
        self.assertIsNone(read()["metrics"])
        self.assertEqual((read()["responses"], read()["output_tokens"]), (1, 9))
        report(metrics)
        with closing(sqlite3.connect(self.db)) as db:
            db.execute("UPDATE nodes SET last_seen='2000-01-01T00:00:00+00:00'")
            db.commit()
        self.assertIsNone(read()["metrics"])
        self.assertIsNone(read()["connected_seconds"])

    def test_upstream_error_releases_reservation(self):
        self.beat()
        chat = self.create(); self.fail = True
        self.assertEqual(self.send(chat, content="Try again").status_code, 502)
        self.assertFalse(self.client.get("/api/nodes", headers=CHAT).json()[0]["busy"])
        self.assertEqual(self.client.get("/api/nodes", headers=CHAT).json()[0]["responses"], 0)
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
                self.assertEqual((await client.get("/api/nodes")).json()[0]["active_chat"], first)
                self.assertEqual((await client.post(f"/api/chats/{first}/message", json={"content": "Overlap"})).status_code, 409)
                self.assertEqual((await client.delete(f"/api/chats/{first}")).status_code, 409)
                response = await client.post(f"/api/chats/{second}/message", json={"content": "Second"})
                self.assertEqual(response.status_code, 503)
                self.assertEqual((await task).status_code, 200)
        self.client.portal.call(concurrent)
        self.assertEqual(len(self.history(first)), 2)
        self.assertEqual(len(self.history(second)), 1)

    def test_select_node_per_chat_and_return_to_auto(self):
        # Both PCs have the same display name. Route using authenticated node IDs.
        self.beat()
        self.beat(node_id="gpu-2", ip="192.168.1.102")
        chat = self.create()
        self.assertEqual(self.send(chat, content="Hi", node_id="http://bad").status_code, 422)
        self.assertEqual(self.send(chat, content="One", node_id="gpu-2").status_code, 200)
        self.assertEqual(self.client.get("/api/chats", headers=CHAT).json()[0]["preferred_node_id"], "gpu-2")
        self.assertEqual(self.send(self.create(), content="Other").status_code, 200)
        self.assertEqual(self.send(chat, content="Two").status_code, 200)
        self.assertEqual(self.send(chat, content="Auto", node_id=None).status_code, 200)
        self.assertEqual(self.hosts, ["192.168.1.102", "192.168.1.101"] * 2)
        self.assertTrue(all(c["preferred_node_id"] is None for c in self.client.get("/api/chats", headers=CHAT).json()))

    def test_selected_node_unavailable_never_falls_back_including_retry(self):
        self.beat()
        self.beat(node_id="gpu-2", ip="192.168.1.102", status="in_game")
        chat = self.create()
        self.assertEqual(self.send(chat, content="Private", node_id="gpu-2").status_code, 503)
        self.assertEqual(self.send(chat, retry=True).status_code, 503)
        self.beat(node_id="gpu-2", ip="192.168.1.102")
        self.app.state.reserved_endpoints.add("http://192.168.1.102:8080")
        self.assertEqual(self.send(chat, retry=True).status_code, 503)
        self.app.state.reserved_endpoints.clear()
        with closing(sqlite3.connect(self.db)) as db:
            db.execute("UPDATE nodes SET last_seen='2000-01-01T00:00:00+00:00' WHERE node_id='gpu-2'")
            db.commit()
        self.assertEqual(self.send(chat, retry=True).status_code, 503)
        self.assertEqual(self.send(chat, retry=True, node_id="missing").status_code, 503)
        self.assertFalse(self.calls)
        self.assertEqual(self.send(chat, retry=True, node_id="gpu-1").status_code, 200)
        self.assertEqual(self.hosts, ["192.168.1.101"])
        self.assertEqual(len(self.history(chat)), 2)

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

    def test_model_selection_routes_and_persists_per_chat(self):
        for i, models in enumerate((["first"], ["second"]), 1):
            report = node(node_id=f"gpu-{i}", ip=f"192.168.1.10{i}")
            self.client.post("/api/nodes/heartbeat", json={**report, "models": models}, headers=WORKER).raise_for_status()
        self.models = ["first", "second", "personal"]
        chat = self.create()
        self.assertEqual(self.send(chat, content="Hi", model="second").status_code, 200)
        self.assertEqual(self.hosts[-1], "192.168.1.102")
        self.assertEqual(self.send(chat, content="More").status_code, 200)
        self.assertEqual(self.calls[-1]["model"], "second")
        self.assertEqual(self.send(chat, content="Switch", model="first", node_id="gpu-2").status_code, 503)
        self.assertEqual(self.send(chat, retry=True, node_id=None).status_code, 200)
        self.assertEqual(self.hosts[-1], "192.168.1.101")
        self.assertEqual([m["model_name"] for m in self.history(chat) if m["role"] == "assistant"],
                         ["second", "second", "first"])
        self.assertEqual(self.send(chat, content="Stop", model="personal").status_code, 503)
        self.assertEqual(len(self.calls), 3)
        self.assertEqual(self.send(chat, retry=True, model="private model").status_code, 422)

    def test_model_catalog_private_and_cached(self):
        with patch("gateway.main.catalog", return_value={"items": [], "checked": 1}) as fetch:
            self.assertEqual(self.client.get("/api/models").status_code, 401)
            fetch.assert_not_called()
            for _ in range(2):
                self.assertEqual(self.client.get("/api/models", headers=CHAT).status_code, 200)
            fetch.assert_called_once()

    def test_chat_model_is_pinned_and_missing_model_does_not_fall_back(self):
        self.beat(); chat = self.create()
        self.assertEqual(self.send(chat, content="First").status_code, 200)
        self.models = ["different-model", "test-model"]
        self.assertEqual(self.send(chat, content="Second").status_code, 200)
        self.assertEqual(self.calls[-1]["model"], "test-model")
        self.models = ["different-model"]
        self.assertEqual(self.send(chat, content="Third").status_code, 503)
        self.assertEqual(len(self.calls), 2)
        self.models = ["test-model"]
        self.assertEqual(self.send(chat, retry=True).status_code, 200)

    def test_old_database_migration_preserves_messages(self):
        from gateway.database import Database
        old = Path(self.temp.name) / "old.sqlite3"
        with closing(sqlite3.connect(old)) as db:
            db.executescript("""
                CREATE TABLE chats (id TEXT PRIMARY KEY, title TEXT NOT NULL, created_at TEXT NOT NULL);
                CREATE TABLE messages (id INTEGER PRIMARY KEY, chat_id TEXT NOT NULL, role TEXT NOT NULL,
                                       content TEXT NOT NULL, node_name TEXT, created_at TEXT NOT NULL);
                INSERT INTO chats VALUES ('old', 'Saved chat', '2026-01-01');
                INSERT INTO messages VALUES (1, 'old', 'user', 'Keep me', NULL, '2026-01-01');
            """)
        upgraded = Database(old)
        upgraded.initialize(); upgraded.initialize()
        self.assertEqual(upgraded.get_messages("old")[0]["content"], "Keep me")
        self.assertIsNone(upgraded.get_chat_model("old"))

    def test_monitor_migration_counts_only_unambiguous_historical_names_once(self):
        from gateway.database import Database
        old = Path(self.temp.name) / "legacy.sqlite3"
        with closing(sqlite3.connect(old)) as db:
            db.executescript("""
                CREATE TABLE nodes(node_id TEXT PRIMARY KEY, name TEXT, gpu_model TEXT,
                                   endpoint_url TEXT, status TEXT, last_seen TEXT);
                INSERT INTO nodes VALUES ('a','PC','GPU','1','online','2000-01-01T00:00:00+00:00'),
                                         ('b','PC','GPU','2','online','2000-01-01T00:00:00+00:00'),
                                         ('c','Mac','GPU','3','online','2000-01-01T00:00:00+00:00');
                CREATE TABLE messages(id INTEGER PRIMARY KEY, chat_id TEXT, role TEXT, node_name TEXT);
                INSERT INTO messages VALUES (1,'chat','assistant','Mac'), (2,'chat','assistant','PC');
            """)
        db = Database(old)
        db.initialize()
        db.initialize()
        self.assertEqual({n["node_id"]: n["responses"] for n in db.list_nodes()}, {"a": 0, "b": 0, "c": 1})

    def test_context_limit_keeps_history_and_makes_no_inference_call(self):
        with patch.dict(os.environ, {"CONTEXT_TOKENS": "4096", "MAX_OUTPUT_TOKENS": "1024"}):
            app = create_app(self.db, "worker-secret", "chat-secret", ["192.168.1.101"],
                             self.transport)
        with TestClient(app) as client:
            client.post("/api/nodes/heartbeat", json=node(), headers=WORKER)
            chat = client.post("/api/chats", headers=CHAT).json()["id"]
            response = client.post(f"/api/chats/{chat}/message", headers=CHAT, json={"content": "á" * 2000})
            self.assertEqual(response.status_code, 413)
            history = client.get(f"/api/chats/{chat}/messages", headers=CHAT).json()
            self.assertEqual(len(history), 1)
            self.assertEqual(history[0]["content"], "á" * 2000)
            self.assertFalse(self.calls)

    def test_local_host_allowlist_blocks_rebinding(self):
        with patch.dict(os.environ, {"ALLOWED_HTTP_HOSTS": "127.0.0.1,localhost"}):
            app = create_app(self.db, "worker-secret", "chat-secret", ["127.0.0.1"])
        with TestClient(app, base_url="http://localhost") as client:
            self.assertEqual(client.get("/").status_code, 200)
            self.assertEqual(client.get("/", headers={"Host": "untrusted.example"}).status_code, 400)

    def test_personal_tokens_isolate_chats_and_cannot_be_used_as_worker_tokens(self):
        import json
        alice = {"Authorization": "Bearer " + "a" * 32}
        bob = {"Authorization": "Bearer " + "b" * 32}
        with patch.dict(os.environ, {"CHAT_USERS": json.dumps({"alice": "a" * 32, "bob": "b" * 32})}):
            app = create_app(self.db, "worker-secret", "", ["192.168.1.101"], self.transport)
        with TestClient(app) as client:
            chat = client.post("/api/chats", headers=alice).json()["id"]
            self.assertEqual(client.get("/api/chats", headers=bob).json(), [])
            self.assertEqual(client.get(f"/api/chats/{chat}/messages", headers=bob).status_code, 404)
            self.assertEqual(client.delete(f"/api/chats/{chat}", headers=bob).status_code, 404)
            self.assertEqual(client.post(f"/api/chats/{chat}/message", headers=bob, json={"content": "Intrude"}).status_code, 404)
            self.assertEqual(client.post("/api/nodes/heartbeat", headers=alice, json=node()).status_code, 401)
            self.assertEqual(client.get("/api/chats").status_code, 401)
            client.post("/api/nodes/heartbeat", headers=WORKER, json=node())
            app.state.reservations["gpu-1"] = ("alice", chat, 0, "test-model")
            self.assertEqual(client.get("/api/nodes", headers=alice).json()[0]["active_chat"], chat)
            self.assertIsNone(client.get("/api/nodes", headers=bob).json()[0]["active_chat"])
            app.state.reservations.clear()
            self.assertEqual(client.post(f"/api/chats/{chat}/message", headers=alice, json={"content": "My chat"}).status_code, 200)
            self.assertEqual(len(client.get(f"/api/chats/{chat}/messages", headers=alice).json()), 2)
            self.assertEqual(client.get(f"/api/chats/{chat}/messages", headers=bob).status_code, 404)

    def test_oversized_chunked_body_is_rejected_before_chat_write(self):
        chat = self.create()
        def chunks():
            yield b'{"content":"'
            for _ in range(5):
                yield b'x' * 65536
            yield b'"}'
        response = self.client.post(f"/api/chats/{chat}/message", headers=CHAT, content=chunks())
        self.assertEqual(response.status_code, 413)
        self.assertEqual(self.history(chat), [])

    def test_device_credential_is_bound_to_node_endpoint_and_revocable(self):
        import json
        registry = Path(self.temp.name) / "nodes.json"
        credential = {"Authorization": "Bearer " + "n" * 32}
        registry.write_text(json.dumps({"gpu-1": {"token": "n" * 32, "endpoint_url": "http://192.168.1.101:8080"}}))
        with patch.dict(os.environ, {"NODE_CREDENTIALS_FILE": str(registry)}):
            app = create_app(self.db, "worker-secret", "chat-secret", ["192.168.1.101", "192.168.1.102"])
        with TestClient(app) as client:
            self.assertEqual(client.post("/api/nodes/heartbeat", json=node(), headers=credential).status_code, 200)
            self.assertEqual(client.post("/api/nodes/heartbeat", json=node(node_id="gpu-2"), headers=credential).status_code, 401)
            self.assertEqual(client.post("/api/nodes/heartbeat", json=node(ip="192.168.1.102"), headers=credential).status_code, 403)
            self.assertEqual(client.post("/api/nodes/heartbeat", json=node(), headers=WORKER).status_code, 401)
            self.assertEqual(client.get("/api/chats", headers=credential).status_code, 401)
            registry.write_text("{}")
            self.assertEqual(client.post("/api/nodes/heartbeat", json=node(), headers=credential).status_code, 401)
            registry.write_text("broken JSON")
            self.assertEqual(client.post("/api/nodes/heartbeat", json=node(), headers=credential).status_code, 503)
            registry.unlink()
            self.assertEqual(client.post("/api/nodes/heartbeat", json=node(), headers=credential).status_code, 503)


if __name__ == "__main__":
    unittest.main()
