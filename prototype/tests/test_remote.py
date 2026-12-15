"""Remote invitations, assignment, reply boundaries and local inference."""

from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

import approve_node
from gateway.main import create_app
import node_service
from node_config import MODEL, PUBLIC_GATEWAY, load_json, validate_invite
import setup_node
from test_worker import worker


CHAT = {"Authorization": "Bearer user-secret"}
POLL = "/api/nodes/poll"
RESULT = "/api/nodes/result"
NODE = {"node_id": "remote", "gpu_model": "CPU", "name": "Test PC", "status": "online"}
AUTH = {"Authorization": "Bearer " + "a" * 43}


class RemoteTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.registry = self.root / "registry.json"
        self.registry.write_text(json.dumps({
            "remote": {"token": "a" * 43, "endpoint_url": "pull://remote"},
            "other": {"token": "b" * 43, "endpoint_url": "pull://other"},
            "home": {"token": "c" * 43, "endpoint_url": "http://127.0.0.1:11435"}}))
        self.invite = {"version": 2, "model": MODEL, "gateway": PUBLIC_GATEWAY,
                       "node_id": "remote", "worker_token": "a" * 43}

    def gateway(self):
        with patch.dict(os.environ, NODE_CREDENTIALS_FILE=str(self.registry), LLM_MODEL=MODEL,
                        CHAT_USERS="{}", ALLOWED_HTTP_HOSTS="*", INFERENCE_TIMEOUT_SECONDS="2"):
            app = create_app(self.root / "db", "", "user-secret", ["127.0.0.1"])
        return self.enterContext(TestClient(app))

    def test_isolation(self):
        client = self.gateway()
        paused = {**NODE, "status": "in_game"}
        for headers in ({}, CHAT, {"Authorization": "Bearer " + "b" * 43}):
            self.assertEqual(client.post(POLL, headers=headers, json=paused).status_code, 401)
        self.assertEqual(client.get("/api/chats", headers=AUTH).status_code, 401)
        self.assertEqual(client.post(POLL, headers={"Authorization": "Bearer " + "c" * 43},
                                     json={**paused, "node_id": "home"}).status_code, 403)
        target = {**paused, "endpoint_url": "http://127.0.0.1:11435"}
        self.assertEqual(client.post(POLL, headers=AUTH, json=target).status_code, 422)
        self.assertEqual(client.post("/api/nodes/heartbeat", headers=AUTH, json=target).status_code, 403)
        self.assertEqual(client.post(POLL, headers=AUTH, json=paused).status_code, 204)
        chat = client.post("/api/chats", headers=CHAT).json()["id"]
        self.assertEqual(client.post(f"/api/chats/{chat}/message", headers=CHAT, json={"content": "Hi"}).status_code, 503)
        self.registry.write_text("{}")
        self.assertEqual(client.post(POLL, headers=AUTH, json=paused).status_code, 401)

    def start_poll(self, client, pool, node=NODE):
        future = pool.submit(client.post, POLL, headers=AUTH, json=node)
        for _ in range(100):
            if client.get("/api/nodes", headers=CHAT).json():
                return future
            time.sleep(.01)
        self.fail("Node never became online")

    def test_single_assignment_and_result(self):
        client = self.gateway()
        chat = client.post("/api/chats", headers=CHAT).json()["id"]
        with ThreadPoolExecutor(2) as pool:
            poll = self.start_poll(client, pool)
            client.post("/api/nodes/heartbeat", headers={"Authorization": "Bearer " + "c"*43},
                        json={**NODE, "node_id": "home", "name": "Z Local", "endpoint_url": "http://127.0.0.1:11435"}).raise_for_status()
            turn = pool.submit(client.post, f"/api/chats/{chat}/message", headers=CHAT,
                               json={"content": "Hi", "node_id": "remote"})
            job = poll.result(timeout=3).json()
            self.assertEqual(job["model"], MODEL)
            self.assertEqual(job["messages"][-1], {"role": "user", "content": "Hi"})
            self.assertEqual(client.get("/api/nodes", headers=CHAT).json()[0]["busy"], True)
            result = {"node_id": "remote", "content": "Hello", "completion_tokens": 7, "job_id": job["job_id"]}
            self.assertEqual(client.post(RESULT, headers=CHAT, json=result).status_code, 401)
            self.assertEqual(client.post(RESULT, headers={"Authorization": "Bearer " + "b" * 43},
                                         json={**result, "node_id": "other"}).status_code, 409)
            self.assertEqual(client.post(RESULT, headers=AUTH, json={**result, "job_id": "f"*32}).status_code, 409)
            self.assertEqual(client.post(RESULT, headers=AUTH, json=result).status_code, 204)
            answer = turn.result().json()["assistant_message"]
            self.assertEqual(client.get("/api/nodes", headers=CHAT).json()[0]["output_tokens"], 7)
            self.assertEqual((answer["node_name"], answer["model_name"], answer["content"]), ("Test PC", MODEL, "Hello"))
            self.assertEqual(client.post(RESULT, headers=AUTH, json=result).status_code, 409)

    def test_remote_node_receives_only_the_selected_model(self):
        client = self.gateway()
        chat = client.post("/api/chats", headers=CHAT).json()["id"]
        with ThreadPoolExecutor(2) as pool:
            poll = self.start_poll(client, pool, {**NODE, "models":[MODEL, "second"]})
            turn = pool.submit(client.post, f"/api/chats/{chat}/message", headers=CHAT,
                               json={"content":"Hi", "model":"second"})
            job = poll.result(timeout=3).json()
            self.assertEqual(job["model"], "second")
            client.post(RESULT, headers=AUTH, json={"node_id":"remote", "job_id":job["job_id"], "content":"OK"}).raise_for_status()
            self.assertEqual(turn.result().json()["assistant_message"]["model_name"], "second")

    def test_revocation_during_wait_prevents_prompt_delivery(self):
        client = self.gateway()
        chat = client.post("/api/chats", headers=CHAT).json()["id"]
        with ThreadPoolExecutor(2) as pool:
            poll = self.start_poll(client, pool)
            self.registry.write_text("{}")
            turn = pool.submit(client.post, f"/api/chats/{chat}/message", headers=CHAT, json={"content": "private"})
            response = poll.result(timeout=3)
            self.assertEqual(response.status_code, 401)
            self.assertNotIn("private", response.text)
            self.assertEqual(turn.result().status_code, 502)
            self.assertFalse(client.get("/api/nodes", headers=CHAT).json()[0]["busy"])

    @unittest.skipIf(os.name == "nt", "Coordinator runs on Ubuntu")
    def test_issue_unique_invitation(self):
        path = self.root / "private.json"
        approve_node.issue_remote("new-pc", self.registry, path)
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        registry = load_json(self.registry)
        self.assertIn("home", registry)
        self.assertEqual(registry["new-pc"]["token"], load_json(path)["worker_token"])
        self.assertEqual(registry["new-pc"]["endpoint_url"], "pull://new-pc")
        with self.assertRaises(ValueError):
            approve_node.issue_remote("new-pc", self.registry, self.root / "another.json")

    @unittest.skipIf(os.name == "nt", "Coordinator runs on Ubuntu")
    def test_revoke_only_the_selected_https_node(self):
        with self.assertRaises(ValueError):
            approve_node.revoke_remote("home", self.registry)
        approve_node.revoke_remote("remote", self.registry)
        self.assertEqual(set(load_json(self.registry)), {"home", "other"})

    def test_enrollment_without_ssh(self):
        with patch.object(setup_node, "STATE", self.root), patch.object(setup_node, "ask", return_value="example"):
            request = setup_node.remote_request(self.invite)
            (self.root / "request.json").write_text(json.dumps(request))
            (self.root / "invite.json").write_text(json.dumps(self.invite))
            self.assertEqual(node_service.identity(), (request, self.invite))
            for bad in ({"gateway": "http://example.net"}, {"node_id": "another"}, {"worker_token": "short"}):
                with self.assertRaises(ValueError):
                    validate_invite({**self.invite, **bad}, request)
            with patch.object(setup_node, "pause_remote") as probe, patch.object(setup_node.subprocess, "Popen") as process:
                port, tunnel, payload = setup_node.connect_node(self.invite, request, [], None)
                process.assert_not_called()
                self.assertEqual((port, tunnel, payload["status"]), (None, None, "in_game"))
                probe.assert_called_once_with(self.invite, payload)
            env = setup_node.worker_environment(self.invite, request, port)
            self.assertEqual(env["GATEWAY_URL"], PUBLIC_GATEWAY)
            self.assertEqual(env["NODE_ENDPOINT_URL"], "pull")

    def test_local_inference_is_constrained_and_secret_free(self):
        calls = []
        def upstream(request):
            calls.append(request)
            if request.url.host == "127.0.0.1":
                self.assertEqual(str(request.url), "http://127.0.0.1:11434/v1/chat/completions")
                self.assertNotIn("authorization", request.headers)
                self.assertNotIn("tools", json.loads(request.content))
                return httpx.Response(200, json={"model": MODEL, "usage": {"completion_tokens": 1}, "choices": [{"message": {"content": "ok"}}]})
            self.assertEqual(str(request.url), PUBLIC_GATEWAY + RESULT)
            self.assertEqual(request.headers["Authorization"], AUTH["Authorization"])
            return httpx.Response(204)
        job = {"job_id": "a"*32, "model": MODEL, "max_tokens": 64, "tools": ["ignored"],
               "messages": [{"role": "user", "content": "Hi"}]}
        env = setup_node.worker_environment(self.invite, {**NODE, "gpu_label": "GPU"}, None)
        real_client = httpx.Client
        with patch.dict(os.environ, env), patch.object(worker.httpx, "Client",
                side_effect=lambda **kw: real_client(transport=httpx.MockTransport(upstream), **kw)):
            instance = worker.Worker("online")
            instance.complete_remote(job, True)
            self.assertEqual(json.loads(calls[-1].content)["content"], "ok")
            self.assertEqual(json.loads(calls[-1].content)["completion_tokens"], 1)
            for bad in ({"model": "other"}, {"max_tokens": 999999}, {"messages": [{"role": "user", "content": []}]}):
                instance.complete_remote({**job, **bad}, True)
                self.assertIsNone(json.loads(calls[-1].content)["content"])
            instance.complete_remote(job, False)
            self.assertEqual(len(calls), 6)
