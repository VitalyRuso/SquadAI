"""Check first-run configuration without starting services or accessing the network."""

import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from dotenv import dotenv_values
import run_local


class LocalLauncherTests(unittest.TestCase):
    def test_first_run_creates_private_config_and_next_run_preserves_it(self):
        template = (run_local.ROOT / "local.env.example").read_text()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "local.env.example").write_text(template)
            with patch.object(run_local, "ROOT", root), patch.dict(os.environ, {}, clear=True), \
                    patch.object(run_local.httpx, "Client", side_effect=RuntimeError("stop before network")):
                with self.assertRaisesRegex(RuntimeError, "stop before network"):
                    run_local.main()
                settings = root / ".env.local"
                original = settings.read_text()
                values = dotenv_values(settings)
                self.assertNotIn("GENERATED_WORKER_TOKEN", original)
                self.assertGreaterEqual(len(values["AUTH_TOKEN"]), 32)
                if os.name == "posix":
                    self.assertEqual(settings.stat().st_mode & 0o777, 0o600)
                with self.assertRaisesRegex(RuntimeError, "stop before network"):
                    run_local.main()
                self.assertEqual(settings.read_text(), original)
