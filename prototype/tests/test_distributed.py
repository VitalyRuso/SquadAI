"""Private RPC sessions, placement and routing. No hardware required."""
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock

import distributed as dist
import setup_node
from node_config import ssh_command
from test_node_setup import invite, request
from test_worker import worker


LOG = """load_tensors: CUDA0 model buffer size = 3804.86 MiB
load_tensors: RPC0[127.0.0.1:50052] model buffer size = 1056.42 MiB
listening on http://127.0.0.1:11439
"""


class DistributedTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(dist, "SESSION", self.root / "session.json"))

    def test_only_local_gguf_and_loopback_tunnels(self):
        path = self.root / "chat.gguf"
        path.write_bytes(b"GGUF")
        actual, name = dist.model_file(str(path))
        self.assertEqual((actual, name), (path.resolve(), "dist-chat"))
        path.write_bytes(b"html")
        with self.assertRaises(ValueError):
            dist.model_file(str(path))
        args = dist.command("llama-server", path, name, "5,2,1", "CUDA0")
        self.assertIn("127.0.0.1:50052,127.0.0.1:50053", args)
        self.assertIn("CUDA0,RPC0,RPC1", args)
        for invalid in ("1", "1,0", "1,-1", "1,2,3,4,5,6", "1,host:50052"):
            with self.assertRaises(ValueError):
                dist.command("llama-server", path, name, invalid, "CUDA0")

    def test_all_devices_must_hold_weights_and_return_text_before_publication(self):
        self.assertEqual(dist.allocations(io.StringIO(LOG), ["CUDA0", "RPC0"]), "3805+1056 MiB")
        for devices in (["CUDA0", "RPC1"], ["CUDA0", "RPC0", "RPC1"]):
            with self.assertRaises(ValueError):
                dist.allocations(io.StringIO(LOG), devices)
        child = Mock(stdout=io.StringIO(LOG), pid=os.getpid())
        child.poll.return_value = None
        with patch.object(dist.subprocess, "Popen", return_value=child), patch.object(dist, "chat_check", side_effect=ValueError):
            with self.assertRaises(ValueError):
                dist.run(["test", "--device", "CUDA0,RPC0"], "dist-chat")
        self.assertFalse(dist.SESSION.exists())
        child.terminate.assert_called_once()

    def test_expired_session_restores_default_and_cannot_supply_a_url(self):
        data = {"pid": os.getpid(), "model": "dist-chat", "weights": "3805+1056 MiB"}
        dist.SESSION.write_text(json.dumps(data))
        self.assertEqual(dist.active_session(), data)
        os.utime(dist.SESSION, (1, 1))
        self.assertIsNone(dist.active_session())
        dist.SESSION.touch()
        with patch("psutil.pid_exists", return_value=False):
            self.assertIsNone(dist.active_session())
        dist.SESSION.write_text(json.dumps({**data, "model": "http://example.org"}))
        with self.assertRaises(ValueError):
            dist.active_session()

    def test_ssh_and_pull_restrict_split_routing(self):
        args = ssh_command(invite(), self.root, 19000, distributed=True)
        self.assertIn("127.0.0.1:11436:127.0.0.1:11439", args)
        env = setup_node.worker_environment({**invite(), "version": 2}, request(), None)
        with patch.dict(os.environ, env):
            os.environ["LOCAL_LLM_URL"] = worker.DISTRIBUTED_URL
            with self.assertRaises(ValueError):
                worker.Worker("online")
            os.environ["LLM_MODEL"] = "dist-chat"
            self.assertEqual(worker.Worker("online").models, ["dist-chat"])
            os.environ["LOCAL_LLM_URL"] = "http://192.168.1.1:11439"
            with self.assertRaises(ValueError):
                worker.Worker("online")
