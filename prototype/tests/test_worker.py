"""Unit tests cover detection policy without requiring a physical GPU."""

import importlib.util
import unittest
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("worker", Path(__file__).resolve().parents[1] / "node-worker" / "worker.py")
worker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(worker)


class WorkerTests(unittest.TestCase):
    def test_game_process_takes_precedence(self):
        with patch.object(worker, "running_game", return_value=True), patch.object(worker, "nvidia_usage") as gpu:
            self.assertEqual(worker.auto_status(set(), 35)[0], "in_game")
            gpu.assert_not_called()

    def test_threshold(self):
        with patch.object(worker, "running_game", return_value=False):
            for load, expected in [(35, "online"), (35.1, "in_game"), (0, "online")]:
                with patch.object(worker, "nvidia_usage", return_value=load):
                    self.assertEqual(worker.auto_status(set(), 35)[0], expected)

    def test_amd_fallback_and_unknown(self):
        with patch.object(worker, "running_game", return_value=False), patch.object(worker, "nvidia_usage", return_value=None):
            with patch.object(worker, "windows_gpu_usage", return_value=70):
                self.assertEqual(worker.auto_status(set(), 35)[0], "in_game")
            with patch.object(worker, "windows_gpu_usage", return_value=None):
                self.assertEqual(worker.auto_status(set(), 35)[0], "online")
                with patch.object(worker, "running_game", return_value=None):
                    self.assertEqual(worker.auto_status(set(), 35)[0], "in_game")

    def test_manual_mode(self):
        env = {"GATEWAY_URL": "http://192.168.1.50:8000", "NODE_ID": "test", "NODE_NAME": "GPU", "GPU_MODEL": "GPU",
               "LOCAL_LLM_URL": "http://127.0.0.1:8080", "NODE_ENDPOINT_URL": "http://192.168.1.101:8080", "AUTH_TOKEN": "test-token"}
        with patch.dict(worker.os.environ, env):
            instance = worker.Worker("auto")
            instance.set_mode("in_game")
            self.assertEqual(instance.mode, "in_game")
            self.assertTrue(instance.wake.is_set())


if __name__ == "__main__":
    unittest.main()
