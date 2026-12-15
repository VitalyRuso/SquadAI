"""Unit tests cover detection policy without requiring a physical GPU."""

import importlib.util
import json
import unittest
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch

import httpx

spec = importlib.util.spec_from_file_location("worker", Path(__file__).resolve().parents[1] / "node-worker" / "worker.py")
worker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(worker)


class WorkerTests(unittest.TestCase):
    def test_native_and_windows_game_names(self):
        for name in ("WoW", "WOW.EXE", "Dota 2", "Cyberpunk2077.exe", "Hades"):
            with self.subTest(name=name), patch.object(worker.psutil, "process_iter",
                    return_value=[SimpleNamespace(info={"name": name})]):
                self.assertTrue(worker.running_game(worker.GAME_PROCESSES))

    def test_launcher_is_not_a_running_game(self):
        with patch.object(worker.psutil, "process_iter", return_value=[SimpleNamespace(info={"name": "Steam"})]):
            self.assertFalse(worker.running_game(worker.GAME_PROCESSES))

    def test_process_only_detection_when_gpu_metrics_are_unavailable(self):
        with patch.object(worker, "nvidia_usage", return_value=None), patch.object(worker, "windows_gpu_usage", return_value=None):
            for detected, expected in ((True, "in_game"), (False, "online"), (None, "in_game")):
                with patch.object(worker, "running_game", return_value=detected):
                    self.assertEqual(worker.auto_status(worker.GAME_PROCESSES, 35)[0], expected)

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

    def test_loopback_endpoint_requires_local_gateway(self):
        env = {"GATEWAY_URL": "http://127.0.0.1:8765", "NODE_ID": "local", "NODE_NAME": "GPU", "GPU_MODEL": "GPU",
               "LOCAL_LLM_URL": "http://127.0.0.1:11434", "NODE_ENDPOINT_URL": "http://127.0.0.1:11434", "AUTH_TOKEN": "secret"}
        with patch.dict(worker.os.environ, env):
            self.assertEqual(worker.Worker("auto").endpoint, env["NODE_ENDPOINT_URL"])
            with patch.dict(worker.os.environ, {"GATEWAY_URL": "http://192.168.1.50:8000"}):
                with self.assertRaises(ValueError):
                    worker.Worker("auto")

    def test_worker_checks_model_health_without_sending_worker_secret_to_inference(self):
        env = {"GATEWAY_URL": "http://127.0.0.1:8765", "NODE_ID": "local", "NODE_NAME": "GPU", "GPU_MODEL": "GPU",
               "LOCAL_LLM_URL": "http://127.0.0.1:11434", "NODE_ENDPOINT_URL": "http://127.0.0.1:11434",
               "AUTH_TOKEN": "worker-secret", "LLM_API_KEY": "", "LLM_MODEL": "local-model"}
        real_client = httpx.Client
        for healthy in (False, True):
            calls = []
            def upstream(request):
                calls.append(request)
                if request.url.path == "/api/ps":
                    return httpx.Response(200, json={"models": [
                        {"name": "unrelated", "size": 20}, {"name": "local-model", "size": 10, "size_vram": 6}]})
                if request.url.port == 11434:
                    return httpx.Response(200, json={"data": [{"id": "local-model"}] if healthy else []})
                return httpx.Response(200, json={})
            with patch.dict(worker.os.environ, env):
                instance = worker.Worker("online")
                instance.wake.wait = lambda timeout: instance.stop.set()
                with patch.object(worker, "gpu_sample", return_value=None), patch.object(worker.httpx, "Client",
                        side_effect=lambda **kwargs: real_client(transport=httpx.MockTransport(upstream), **kwargs)):
                    instance.run(console=False)
            self.assertEqual(instance.last, "online" if healthy else None)
            self.assertEqual(instance.last_error is None, healthy)
            self.assertNotIn("worker-secret", calls[0].headers.get("Authorization", ""))
            self.assertEqual(len(calls), 3 if healthy else 1)
            if healthy:
                self.assertNotIn("worker-secret", calls[1].headers.get("Authorization", ""))
                self.assertEqual(calls[-1].headers["Authorization"], "Bearer worker-secret")
                payload = json.loads(calls[-1].content)
                self.assertEqual(payload["status"], "online")
                self.assertEqual(payload["metrics"]["model_gpu"], 60)
                self.assertNotIn("unrelated", str(payload))
                self.assertGreater(payload["metrics"]["ram_total"], 0)

    def test_adapter_metrics_with_optional_temperature_and_multiple_gpus(self):
        sample = {}
        with patch.object(worker.shutil, "which", return_value="nvidia-smi"), patch.object(worker, "command_output") as run:
            run.return_value = "75, RTX 5070, 9000, 12227, 62"
            self.assertEqual(worker.gpu_sample(sample), 75)
            self.assertEqual(sample, dict(gpu=75, adapter="RTX 5070", vram_used=9000, vram_total=12227, temperature=62))
            run.return_value = "0, RTX, [N/A], [N/A], [N/A]"
            self.assertEqual(worker.gpu_sample({}), 0)
            run.return_value += "\n50, RTX 2, 300, 2048, 43"
            sample = {}
            self.assertEqual(worker.gpu_sample(sample), 50)
            self.assertEqual(sample, {"gpu": 50})


    def test_rejected_heartbeat_is_not_reported_as_available(self):
        env = {"GATEWAY_URL": "http://127.0.0.1:8765", "NODE_ID": "local", "NODE_NAME": "GPU", "GPU_MODEL": "GPU",
               "LOCAL_LLM_URL": "http://127.0.0.1:11434", "NODE_ENDPOINT_URL": "http://127.0.0.1:11434",
               "AUTH_TOKEN": "worker-secret", "LLM_API_KEY": "", "LLM_MODEL": "local-model"}
        def upstream(request):
            if request.url.port == 11434:
                return httpx.Response(200, json={"data": [{"id": "local-model"}]})
            return httpx.Response(401, json={"detail": "revoked"})
        real_client = httpx.Client
        with patch.dict(worker.os.environ, env):
            instance = worker.Worker("online")
            instance.wake.wait = lambda timeout: instance.stop.set()
            with patch.object(worker, "gpu_sample", return_value=None), patch.object(worker.httpx, "Client",
                    side_effect=lambda **kwargs: real_client(transport=httpx.MockTransport(upstream), **kwargs)):
                instance.run(console=False)
        self.assertIsNone(instance.last)
        self.assertIsNone(instance.last_heartbeat)
        self.assertIn("401", instance.last_error)

if __name__ == "__main__":
    unittest.main()
