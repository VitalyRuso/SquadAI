"""Model discovery, explicit local consent and offline fallback. No real downloads."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import httpx
import models
from gateway import catalog
from test_worker import worker


class ModelTests(unittest.TestCase):
    def test_latest_sources_are_local_and_verified(self):
        def read(url):
            if url == catalog.SEARCH:
                return (b'<li><a href="/library/example">text</a></li>'
                        b'<li><a href="/library/audio-only"><span>audio</span></a></li>'
                        b'<li><a href="/library/cloud-only"></a></li>')
            if "cloud-only" in url:
                return b'{"layers":[]}'
            self.assertEqual(url, "https://registry.ollama.ai/v2/library/example/manifests/latest")
            return b'{"layers":[{"mediaType":"application/vnd.ollama.image.model","size":3000000000}]}'
        with patch.object(catalog, "read_public", side_effect=read):
            recent = [item for item in catalog.catalog()["items"] if item["recent"]]
            self.assertEqual([x["source"] for x in recent], ["example:latest"])
            self.assertIsNone(catalog.manifest_size("https://fake.com:latest"))
            self.assertIsNone(catalog.manifest_size("test:cloud"))
        with patch.object(catalog, "read_public", side_effect=OSError):
            backup = catalog.catalog()
            self.assertFalse(backup["checked"])
            self.assertTrue(any(x["model"] == models.MODEL for x in backup["items"]))

    def test_download_requires_consent_disk_and_real_reply(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(models.setup, "STATE", root))
        self.enterContext(patch.object(models, "manifest_size", return_value=3*catalog.GIB))
        disk = self.enterContext(patch.object(models, "disk_gib", return_value=2))
        confirm = self.enterContext(patch.object(models.setup, "confirm", return_value=False))
        # Only stub Ollama. Windows private file permissions need the real whoami and icacls.
        run = self.enterContext(patch.object(models, "subprocess")).run
        api = self.enterContext(patch.object(models.setup, "local_api", return_value={"models": []}))
        with self.assertRaises(ValueError):
            models.install("demo:latest")
        confirm.assert_not_called()
        disk.return_value = 10
        models.install("demo:latest")
        run.assert_not_called()
        confirm.return_value = True
        show = {"capabilities": ["completion"], "parameters": "num_ctx 8192"}
        def replies(text):
            return [{"models":[]}, show, {"status": "success"}, show,
                    {"model": "squadai-demo:latest-8k", "choices": [{"message":{"content":text}}]}]
        api.side_effect = replies("")
        with self.assertRaises(ValueError):
            models.install("demo:latest")
        self.assertFalse((root / "models.txt").exists())
        api.side_effect = replies("OK")
        models.install("demo:latest")
        self.assertEqual((root / "models.txt").read_text().strip(), "squadai-demo:latest-8k")

    def test_worker_shares_only_enabled_local_compatible_models(self):
        def upstream(req):
            name = json.loads(req.content)["model"]
            self.assertNotIn("secret", req.headers.get("authorization", ""))
            info = {"capabilities":["completion"], "parameters":"num_ctx 8192"}
            if name == "small":
                info["parameters"] = "num_ctx 1024"
            if name == "external":
                info["remote_host"] = "remote"
            return httpx.Response(200, json=info)
        instance = worker.Worker.__new__(worker.Worker)
        instance.local_url = "http://127.0.0.1:11434"
        instance.model = "default"
        instance.checked = {}
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        path = root / "models.txt"
        path.write_text("extra\nsmall\nexternal\nmissing\n")
        installed = [{"id": name} for name in ("default","extra","personal","small","external")]
        with patch.object(worker, "MODEL_FILE", path), httpx.Client(
                transport=httpx.MockTransport(upstream), headers={"Authorization":"secret"}) as client:
            instance.update_models(client, installed)
            self.assertEqual(instance.models, ["default","extra"])
            path.unlink()
            instance.update_models(client, installed)
            self.assertEqual(instance.models, ["default"])
