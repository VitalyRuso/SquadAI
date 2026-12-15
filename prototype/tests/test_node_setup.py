"""Onboarding boundaries and file/process behavior; no real enrollment or model download."""

import base64
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import approve_node
from approve_node import approve
import node_config
from node_config import MODEL, load_json, private_write, public_key, ssh_command, validate_invite, validate_request
import setup_node


def key(seed=1):
    raw = b"\x00\x00\x00\x0bssh-ed25519\x00\x00\x00\x20" + bytes([seed]) * 32
    return "ssh-ed25519 " + base64.b64encode(raw).decode()


def request():
    return {"version": 1, "node_id": "node-test", "name": "Test PC", "gpu_label": "CPU", "model": MODEL, "public_key": key()}


def invite():
    return {"version": 1, "node_id": "node-test", "public_key": key(), "model": MODEL, "ssh_host": "192.168.1.10",
            "ssh_user": "manuel", "ssh_port": 22, "remote_port": 11436, "worker_token": "a" * 43, "host_key": key(2)}


class NodeSetupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="node setup ")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_invite_is_bound_to_node_key_and_rejects_command_like_fields(self):
        self.assertEqual(validate_invite(invite(), request())["remote_port"], 11436)
        for field, value in [("node_id", "other"), ("public_key", key(3)), ("ssh_host", "-oProxyCommand=bad"),
                             ("ssh_host", "host\nother"), ("ssh_user", "user;command"), ("remote_port", "11436"),
                             ("remote_port", True), ("remote_port", 80), ("ssh_port", 0), ("worker_token", "short"),
                             ("host_key", "not a key"), ("version", True)]:
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                validate_invite({**invite(), field: value}, request())
        with self.assertRaises(ValueError):
            validate_request({**request(), "name": "bad\nname"})
        with self.assertRaises(ValueError):
            public_key("ssh-ed25519 AAAA")

    def test_private_write_is_atomic_and_permissions_are_restricted(self):
        path = self.root / "invite.json"
        private_write(path, "original")
        with patch.object(node_config.os, "replace", side_effect=OSError("disk error")), self.assertRaises(OSError):
            private_write(path, "new credential")
        self.assertEqual(path.read_text(), "original")
        self.assertFalse(list(self.root.glob(".node-*")))
        if os.name != "nt":
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_large_or_non_object_configuration_is_rejected(self):
        path = self.root / "input.json"
        path.write_text("x" * 65537)
        with self.assertRaises(ValueError):
            load_json(path)
        path.write_text("[]")
        with self.assertRaises(ValueError):
            load_json(path)

    def test_ssh_arguments_pin_host_and_bind_both_forwardings_to_loopback(self):
        command = ssh_command(invite(), self.root, 19000)
        directory = self.root.resolve()  # Windows TEMP can use a short path such as RUNNER~1.
        self.assertIn("127.0.0.1:19000:127.0.0.1:8766", command)
        self.assertIn("127.0.0.1:11436:127.0.0.1:11434", command)
        self.assertIn("StrictHostKeyChecking=yes", command)
        self.assertIn("BatchMode=yes", command)
        self.assertIn(str(directory / "id_ed25519"), command)
        self.assertEqual(command[-1], "192.168.1.10")
        self.assertIn(f'UserKnownHostsFile="{(directory / "known_hosts").as_posix()}"', command)

    def test_prerequisites_accept_supported_platforms_without_installing_anything(self):
        with patch.object(setup_node.shutil, "which", return_value="/tool"):
            for system in ("Linux", "Windows", "Darwin"):
                with patch.object(setup_node.platform, "system", return_value=system):
                    setup_node.prerequisites()
        with patch.object(setup_node.shutil, "which", return_value=None), self.assertRaises(ValueError):
            setup_node.prerequisites()

    def test_download_is_not_started_without_consent(self):
        with patch.object(setup_node, "local_api", return_value={"models": []}), \
             patch.object(setup_node, "confirm", return_value=False), patch.object(setup_node.subprocess, "run") as run:
            with self.assertRaises(ValueError):
                setup_node.prepare_model()
            run.assert_not_called()

    def test_cloud_model_is_rejected_on_every_connection(self):
        with patch.object(setup_node, "local_api", return_value={"remote_host": "cloud", "model_info": {"general.architecture": "qwen35"}}):
            with self.assertRaises(ValueError):
                setup_node.verify_local_model()

    def test_local_probe_requires_a_real_text_response(self):
        replies = [{"models": [{"name": MODEL}]}, {"model_info": {"general.architecture": "qwen35"}, "parameters": "num_ctx 8192"},
                   {"message": {"content": "OK"}}]
        with patch.object(setup_node, "local_api", side_effect=replies) as api, \
             patch.object(setup_node, "confirm", return_value=True), patch.object(setup_node.subprocess, "run") as run:
            setup_node.prepare_model()
            self.assertEqual(api.call_args_list[-1].args[0], "/api/chat")
            run.assert_called_once_with(["ollama", "ps"], check=True)

    def test_incompatible_context_window_is_rejected(self):
        with patch.object(setup_node, "local_api", return_value={"model_info": {"general.architecture": "qwen35"}, "parameters": "num_ctx 4096"}):
            with self.assertRaises(ValueError):
                setup_node.verify_local_model()

    def test_repeated_setup_preserves_identity_without_regenerating_keys(self):
        state = self.root / "state"
        state.mkdir()
        (state / "request.json").write_text(json.dumps(request()))
        (state / "id_ed25519.pub").write_text(key())
        (state / "id_ed25519").write_text("private test fixture")
        with patch.object(setup_node, "STATE", state), patch.object(setup_node.subprocess, "run") as run:
            self.assertEqual(setup_node.prepare_request()["node_id"], "node-test")
            run.assert_not_called()

    def test_cleanup_stops_only_children_started_by_this_session(self):
        own = Mock(); own.poll.return_value = None
        done = Mock(); done.poll.return_value = 0
        setup_node.stop_children([own, done])
        own.terminate.assert_called_once()
        done.terminate.assert_not_called()

    @unittest.skipIf(os.name == "nt", "Administrator approval runs on Ubuntu")
    def test_approval_preserves_existing_keys_and_issues_scoped_credentials(self):
        registry = self.root / "nodes.json"
        registry.write_text(json.dumps({"existing": {"token": "old" * 12, "endpoint_url": "http://127.0.0.1:11435"}}))
        authorized = self.root / "authorized_keys"
        authorized.write_text("existing admin key\n")
        output = self.root / "invite.json"
        value = approve(request(), registry, authorized, key(2), "192.168.1.10", "manuel", 22, output)
        self.assertEqual(value["remote_port"], 11436)
        self.assertTrue(authorized.read_text().startswith("existing admin key\n"))
        self.assertIn('permitopen="127.0.0.1:8766"', authorized.read_text())
        self.assertIn('permitlisten="127.0.0.1:11436"', authorized.read_text())
        self.assertIn('command="/bin/false"', authorized.read_text())
        self.assertEqual(load_json(registry)["node-test"]["token"], load_json(output)["worker_token"])
        self.assertIn("existing", load_json(registry))
        with self.assertRaises(ValueError):
            approve(request(), registry, authorized, key(2), "192.168.1.10", "manuel", 22, self.root / "another.json")

    @unittest.skipIf(os.name == "nt", "Administrator approval runs on Ubuntu")
    def test_failed_registry_write_rolls_back_ssh_access(self):
        registry = self.root / "nodes.json"
        registry.write_text("{}")
        authorized = self.root / "authorized_keys"
        authorized.write_text("existing admin key\n")
        failed = False
        def write(path, text, owner=None):
            nonlocal failed
            if Path(path) == registry and not failed:
                failed = True
                raise OSError("disk error")
            private_write(path, text, owner)
        with patch.object(approve_node, "private_write", side_effect=write), self.assertRaises(OSError):
            approve(request(), registry, authorized, key(2), "192.168.1.10", "manuel", 22, self.root / "invite.json")
        self.assertEqual(authorized.read_text(), "existing admin key\n")
        self.assertEqual(load_json(registry), {})
        self.assertFalse((self.root / "invite.json").exists())


if __name__ == "__main__":
    unittest.main()
