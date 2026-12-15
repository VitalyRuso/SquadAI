"""Run the existing gateway and worker on loopback for a single-user Ollama trial."""

import os
from pathlib import Path
import secrets
import subprocess
import sys

import httpx
from dotenv import load_dotenv
import uvicorn

ROOT = Path(__file__).resolve().parent


def main():
    settings = ROOT / ".env.local"
    if not settings.exists():
        template = (ROOT / "local.env.example").read_text(encoding="utf-8")
        with open(settings, "x", encoding="utf-8", opener=lambda p, flags: os.open(p, flags, 0o600)) as stream:
            stream.write(template.replace("GENERATED_WORKER_TOKEN", secrets.token_urlsafe(32)))
    load_dotenv(settings, override=True)
    # This launcher is deliberately local-only; remote nodes use the normal worker setup.
    expected = {"GATEWAY_URL": "http://127.0.0.1:8765", "LOCAL_LLM_URL": "http://127.0.0.1:11434",
                "NODE_ENDPOINT_URL": "http://127.0.0.1:11434", "ALLOWED_NODE_HOSTS": "127.0.0.1",
                "ALLOWED_HTTP_HOSTS": "127.0.0.1,localhost"}
    if any(os.getenv(key) != value for key, value in expected.items()):
        raise SystemExit("Local trial requires loopback URLs and allowlists from local.env.example.")
    try:
        with httpx.Client(timeout=5, trust_env=False) as client:
            response = client.get(expected["LOCAL_LLM_URL"] + "/v1/models")
            response.raise_for_status()
            installed = {item["id"] for item in response.json()["data"]}
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        raise SystemExit("Start Ollama first with 'ollama serve', then run this launcher again.") from exc
    model = os.environ["LLM_MODEL"]
    if model not in installed or ":cloud" in model:
        raise SystemExit("Install the local model: ollama pull qwen3.5:9b; ollama create squadai-qwen3.5:9b-8k -f prototype/Modelfile")
    os.environ["SQUADAI_LOCAL_TRIAL"] = "1"
    from gateway.main import app
    worker = subprocess.Popen([sys.executable, str(ROOT / "node-worker" / "worker.py"), "--mode", "auto"],
                              stdin=subprocess.DEVNULL)
    print(f"Local chat: http://127.0.0.1:8765 | Model: {model}", flush=True)
    print("Single-user trial. No automatic wake, public access or per-user accounts.", flush=True)
    try:
        uvicorn.run(app, host="127.0.0.1", port=8765, workers=1)
    finally:
        worker.terminate()
        try:
            worker.wait(timeout=5)
        except subprocess.TimeoutExpired:
            worker.kill()
            worker.wait()


if __name__ == "__main__":
    main()
