"""Private email sign-in, optional enrollment and server-side pause."""

import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from gateway.main import create_app
import launch
from node_config import MODEL, PUBLIC_GATEWAY, load_json

ADMIN = {"Authorization": "Bearer " + "x" * 40}
BOB = {"Authorization": "Bearer " + "y" * 40}
WORKER = {"Authorization": "Bearer " + "z" * 40}
EMAIL = {"email": "alice@example.test"}
NODE = {"node_id": "home", "name": "PC", "gpu_model": "GPU", "status": "online",
        "endpoint_url": "http://127.0.0.1:11435"}


class AccessTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.registry = self.root / "registry.json"
        self.registry.write_text(json.dumps({"home": {"owner": "alice", "token": "z"*40,
                                                     "endpoint_url": NODE["endpoint_url"]}}))
        self.enterContext(patch.dict(os.environ, CHAT_USERS=json.dumps({"alice": "x"*40, "bob": "y"*40}),
            CHAT_ADMIN="alice", CHAT_EMAILS=json.dumps({"alice@example.test": "alice", "bob@example.test": "bob"}),
            CHAT_SENDER="teamtest@gmail.com", NODE_CREDENTIALS_FILE=str(self.registry), ALLOWED_HTTP_HOSTS="*",
            PAIR_USERS="alice", LLM_MODEL=MODEL))
        self.client = self.gateway()

    def gateway(self):
        return self.enterContext(TestClient(create_app(self.root / "test.sqlite3", "", "", ["127.0.0.1"])))

    def test_delivery_is_scoped_throttled_and_single_use(self):
        self.assertFalse(self.client.get("/api/auth/options").json()["delivery"])
        with patch("gateway.access.mail") as mail:
            setup = {"password": "abcd efgh ijkl mnop"}
            self.assertEqual(self.client.put("/api/admin/sender", headers=BOB, json=setup).status_code, 403)
            self.assertEqual(self.client.put("/api/admin/sender", headers=ADMIN, json=setup).status_code, 204)
            self.assertTrue(self.client.get("/api/auth/options").json()["delivery"])
            self.assertEqual(self.client.post("/api/admin/code", headers=ADMIN, json=EMAIL).status_code, 403)
            if os.name == "posix":
                self.assertEqual((self.root / "gmail.json").stat().st_mode & 0o777, 0o600)
            for email in [{"email": "other@example.test"}, EMAIL, EMAIL]:
                r = self.client.post("/api/auth/request", json=email)
                self.assertEqual(r.json(), {"accepted": True})
            self.assertEqual(mail.call_count, 2)
            _, recipient, code = mail.call_args.args
            self.assertEqual(recipient, EMAIL["email"])
        verify = {**EMAIL, "code": code}
        result = self.client.post("/api/auth/verify", json=verify)
        session = {"Authorization": "Bearer " + result.json()["token"]}
        self.assertEqual(self.client.post("/api/auth/verify", json=verify).status_code, 400)
        self.client.post("/api/chats", headers=ADMIN)
        self.assertEqual(len(self.client.get("/api/chats", headers=session).json()), 1)
        self.assertEqual(self.client.get("/api/chats", headers=BOB).json(), [])
        self.assertIsNone(self.client.get("/api/runtime", headers=session).json()["sender"])
        self.assertEqual(self.client.put("/api/admin/sender", headers=session, json=setup).status_code, 403)
        self.client.post("/api/auth/logout", headers=session)
        self.assertEqual(self.client.get("/api/chats", headers=session).status_code, 401)

    def test_bad_password_never_saved_or_echoed(self):
        with patch("gateway.access.mail", side_effect=OSError("bad credentials")):
            password = "abcdefghijklmnop"
            response = self.client.put("/api/admin/sender", headers=ADMIN, json={"password": password})
            self.assertEqual(response.status_code, 502)
            self.assertNotIn(password, response.text)
            self.assertFalse((self.root / "gmail.json").exists())

    def test_manual_code_attempt_limit_and_expiry(self):
        self.assertEqual(self.client.post("/api/admin/code", headers=BOB, json=EMAIL).status_code, 403)
        with patch("gateway.access.secrets.randbelow", return_value=1234):
            self.client.post("/api/admin/code", headers=ADMIN, json=EMAIL)
            for code in ["00000000"] * 5 + ["00001234"]:
                self.assertEqual(self.client.post("/api/auth/verify", json={**EMAIL, "code": code}).status_code, 400)
            with patch("gateway.access.time", **{"monotonic.return_value": 1}):
                self.client.post("/api/admin/code", headers=ADMIN, json=EMAIL)
            with patch("gateway.access.time", **{"monotonic.return_value": 601}):
                self.assertEqual(self.client.post("/api/auth/verify", json={**EMAIL, "code": "00001234"}).status_code, 400)

    def test_only_node_owner_sees_free_disk(self):
        self.client.post("/api/nodes/heartbeat", json={**NODE, "metrics":{"disk_free_gib":22}}, headers=WORKER).raise_for_status()
        self.assertEqual(self.client.get("/api/nodes", headers=ADMIN).json()[0]["disk_free_gib"], 22)
        other = self.client.get("/api/nodes", headers=BOB).json()[0]
        self.assertNotIn("disk_free_gib", other)
        self.assertNotIn("disk_free_gib", other["metrics"])

    def test_owner_pause_survives_heartbeats_and_restart(self):
        self.client.post("/api/nodes/heartbeat", json=NODE, headers=WORKER).raise_for_status()
        path = "/api/nodes/home/sharing"
        self.assertFalse(self.client.get("/api/nodes", headers=BOB).json()[0]["can_control"])
        for headers in (BOB, WORKER, {}):
            self.assertIn(self.client.put(path, headers=headers, json={"enabled": False}).status_code, (401, 403))
        self.client.put(path, headers=ADMIN, json={"enabled": False}).raise_for_status()
        client = self.gateway()
        client.post("/api/nodes/heartbeat", json=NODE, headers=WORKER).raise_for_status()
        node = client.get("/api/nodes", headers=ADMIN).json()[0]
        self.assertTrue(node["can_control"])
        self.assertFalse(node["sharing"])
        chat = client.post("/api/chats", headers=BOB).json()["id"]
        self.assertEqual(client.post(f"/api/chats/{chat}/message", headers=BOB, json={"content":"hi"}).status_code, 503)
        self.assertEqual(client.post(f"/api/chats/{chat}/message", headers=BOB,
                                     json={"retry": True, "node_id": "home"}).status_code, 503)
        client.put(path, headers=ADMIN, json={"enabled": True}).raise_for_status()
        self.assertTrue(client.get("/api/nodes", headers=BOB).json()[0]["sharing"])

    @unittest.skipIf(os.name != "posix", "Enrollment runs on the Ubuntu coordinator")
    def test_enrollment_once_for_approved_owner(self):
        self.assertEqual(self.client.post("/api/pair/code", headers=BOB).status_code, 403)
        code = self.client.post("/api/pair/code", headers=ADMIN).json()
        result = self.client.post("/api/pair/claim", json=code).json()
        self.assertEqual(result["gateway"], PUBLIC_GATEWAY)
        self.assertEqual(self.client.post("/api/pair/claim", json=code).status_code, 403)
        self.assertEqual(load_json(self.registry)[result["node_id"]]["owner"], "alice")
        with patch.object(launch.http.client, "HTTPSConnection") as https:
            response = https.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = json.dumps(result).encode()
            self.assertEqual(launch.claim("abcd-1234-abcd-1234"), result)
            self.assertEqual(https.return_value.request.call_args.args[1], "/api/pair/claim")

    def test_launcher_chat_only(self):
        with patch.object(launch.setup_node, "STATE", self.root), patch.object(launch.webbrowser, "open") as browser, \
                patch("builtins.input", return_value=""), patch.object(launch, "claim") as claim:
            self.assertEqual(launch.main(), 0)
            browser.assert_called_once_with(PUBLIC_GATEWAY + "/")
            claim.assert_not_called()
