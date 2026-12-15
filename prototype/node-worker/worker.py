"""Node worker: advertise local inference availability with optional GPU/game detection."""

import argparse
import json
import logging
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import psutil
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
GAME_PROCESSES = {
    "cs2.exe", "valorant-win64-shipping.exe", "fortniteclient-win64-shipping.exe",
    "r5apex.exe", "overwatch.exe", "cod.exe", "gta5.exe", "gta5_enhanced.exe",
    "rdr2.exe", "cyberpunk2077.exe", "eldenring.exe", "helldivers2.exe",
    "league of legends.exe", "dota2.exe", "bf2042.exe", "bf6.exe", "pubg.exe",
    "tslgame.exe", "minecraft.windows.exe", "rocketleague.exe", "starfield.exe",
    "destiny2.exe", "rainbowsix.exe", "worldofwarcraft.exe", "wow.exe",
}
# Native ports commonly omit the Windows executable suffix.
GAME_PROCESSES |= {name.removesuffix(".exe") for name in GAME_PROCESSES}
GAME_PROCESSES |= {"dota 2", "world of warcraft", "leagueoflegends", "baldur's gate 3", "stardew valley", "hades", "hades ii"}
HEARTBEAT_SECONDS = 10
log = logging.getLogger("squadai.worker")


def command_output(args, timeout=3):
    return subprocess.run(args, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, check=True,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout


def nvidia_usage():
    binary = shutil.which("nvidia-smi")
    if not binary:
        candidate = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "NVIDIA Corporation" / "NVSMI" / "nvidia-smi.exe"
        if candidate.is_file():
            binary = str(candidate)
    if not binary:
        return None
    args = [binary, "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"]
    if os.getenv("GPU_INDEX", "").strip():
        args += ["--id=" + os.environ["GPU_INDEX"].strip()]
    try:
        values = [float(line.strip()) for line in command_output(args, 2).splitlines() if line.strip()]
        return max(values) if values else None
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def windows_gpu_usage():
    """Aggregate per-process engine counters, without double-counting parallel engines."""
    if os.name != "nt":
        return None
    script = ("$ErrorActionPreference='Stop'; Get-CimInstance "
              "-ClassName Win32_PerfFormattedData_GPUPerformanceCounters_GPUEngine | "
              "Select-Object Name,UtilizationPercentage | ConvertTo-Json -Compress")
    try:
        raw = command_output(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script], 3)
        rows = json.loads(raw)
        if isinstance(rows, dict):
            rows = [rows]
        engines = {}
        for row in rows:
            name = row["Name"].lower()
            match = re.search(r"(luid_.+?_phys_\d+_eng_\d+)_engtype_(.+)$", name)
            if not match or not any(kind in match[2] for kind in ("3d", "compute", "graphics")):
                continue
            engines[match[1]] = engines.get(match[1], 0) + float(row["UtilizationPercentage"])
        return min(100.0, max(engines.values(), default=0.0)) if rows else None
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, KeyError, AttributeError):
        return None


def running_game(game_names):
    # shortcut: process names cover known games only; add exact names for new titles.
    game_names = {name.casefold() for name in game_names}
    try:
        for process in psutil.process_iter(["name"], ad_value=None):
            try:
                if (process.info.get("name") or "").casefold() in game_names:
                    return True
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        return False
    except (psutil.Error, OSError):
        return None


def auto_status(game_names, threshold):
    game = running_game(game_names)
    if game is True:
        return "in_game", "Game process detected"
    usage = nvidia_usage()
    if usage is None:
        usage = windows_gpu_usage()
    if usage is not None:
        return ("in_game" if usage > threshold else "online"), f"GPU utilization: {usage:.1f}%"
    if game is False:
        return "online", "GPU metrics unavailable; using game-process detection"
    return "in_game", "GPU and process detection unavailable; withholding GPU"


def required(name):
    value = os.getenv(name, "").strip()
    if not value:
        raise ValueError(f"{name} must be configured.")
    return value


def origin(value, name):
    try:
        url = urlsplit(value)
        if (url.scheme not in {"http", "https"} or not url.hostname or url.username is not None
                or url.password is not None or url.query or url.fragment or url.path not in {"", "/"}
                or (url.port is not None and url.port == 0)):
            raise ValueError
    except ValueError:
        raise ValueError(f"{name} must be an HTTP(S) origin without a path.") from None
    return value.rstrip("/")


class Worker:
    def __init__(self, mode):
        self.gateway = origin(required("GATEWAY_URL"), "GATEWAY_URL")
        self.node_id = required("NODE_ID")
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", self.node_id):
            raise ValueError("NODE_ID must contain only letters, numbers, underscores, dots or hyphens.")
        self.name = required("NODE_NAME")
        self.gpu = required("GPU_MODEL")
        self.local_url = origin(required("LOCAL_LLM_URL"), "LOCAL_LLM_URL")
        self.remote = os.getenv("NODE_ENDPOINT_URL") == "pull"
        self.generation = None
        if self.remote:
            if not self.gateway.startswith("https://") or self.local_url != "http://127.0.0.1:11434":
                raise ValueError("Remote nodes require HTTPS and local Ollama on loopback.")
            self.model = required("LLM_MODEL")
        else:
            self.endpoint = origin(os.getenv("NODE_ENDPOINT_URL", "").strip() or self.local_url, "NODE_ENDPOINT_URL")
            loopback = {"localhost", "127.0.0.1", "::1"}
            endpoint_host = urlsplit(self.endpoint).hostname
            if (endpoint_host in {"0.0.0.0", "::"}
                    or (endpoint_host in loopback and urlsplit(self.gateway).hostname not in loopback)):
                raise ValueError("NODE_ENDPOINT_URL must be reachable from the gateway, not a local-only address.")
        self.token = required("AUTH_TOKEN")
        self.threshold = float(os.getenv("GPU_THRESHOLD", "35"))
        if not 0 <= self.threshold <= 100:
            raise ValueError("GPU_THRESHOLD must be between 0 and 100.")
        self.game_names = GAME_PROCESSES | {name.strip().lower() for name in os.getenv("GAME_PROCESSES", "").split(",") if name.strip()}
        self.mode = mode
        self.lock = threading.Lock()
        self.wake = threading.Event()
        self.stop = threading.Event()
        self.last = None
        self.last_heartbeat = None
        self.last_error = None

    def set_mode(self, mode):
        with self.lock:
            self.mode = mode
            self.wake.set()
        log.info("Mode set to %s.", mode)

    def console(self):
        while not self.stop.is_set():
            try:
                command = input().strip().lower()
            except (EOFError, OSError):
                return
            if command in {"online", "in_game", "auto"}:
                self.set_mode(command)
            elif command in {"quit", "exit"}:
                self.stop.set()
                self.wake.set()
                return
            elif command == "status":
                with self.lock:
                    log.info("Mode: %s; last detected status: %s.", self.mode, self.last or "unknown")
            elif command:
                log.info("Commands: online, in_game, auto, status, quit.")

    def complete_remote(self, job, allowed):
        result = {"node_id": self.node_id, "job_id": job["job_id"], "content": None}
        try:
            if allowed and not self.stop.is_set():
                messages = job["messages"]
                limit = job["max_tokens"]
                if (job["model"] != self.model or type(limit) is not int or not 1 <= limit <= 2048
                        or not isinstance(messages, list) or not messages
                        or any(not isinstance(m, dict) or set(m) != {"role", "content"}
                               or m["role"] not in ("system", "user", "assistant")
                               or not isinstance(m["content"], str) for m in messages)
                        or sum(len(m["content"].encode()) + 64 for m in messages) + limit > 8192):
                    raise ValueError("Invalid job")
                # Only text goes to local Ollama. Never forward a URL, tools or node credentials.
                body = {"model": self.model, "messages": messages, "max_tokens": limit,
                        "stream": False, "reasoning_effort": "none"}
                with httpx.Client(timeout=90, trust_env=False) as local:
                    response = local.post(self.local_url + "/v1/chat/completions", json=body)
                    response.raise_for_status()
                    data = response.json()
                    choice = data["choices"][0]
                    text = choice["message"]["content"]
                    if data.get("model", self.model) != self.model or not isinstance(text, str) or len(text) > 32000:
                        raise ValueError("Invalid local reply")
                    result.update(content=text, truncated=choice.get("finish_reason") == "length")
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError, IndexError) as exc:
            log.warning("Remote job failed (%s).", type(exc).__name__)
        try:
            with httpx.Client(timeout=5, trust_env=False) as client:
                reply = client.post(self.gateway + "/api/nodes/result", json=result,
                                    headers={"Authorization": "Bearer " + self.token})
                reply.raise_for_status()
                log.info("Remote job result accepted.")
        except httpx.HTTPError as exc:
            log.warning("Could not deliver job result (%s).", type(exc).__name__)

    def run(self, console=True):
        if console:
            threading.Thread(target=self.console, name="worker-console", daemon=True).start()
        log.info("Worker %s started%s", self.node_id,
                 ". Commands: online, in_game, auto, status, quit." if console else " in background mode.")
        with httpx.Client(timeout=httpx.Timeout(4, connect=2), trust_env=False,
                          follow_redirects=False, headers={"Authorization": f"Bearer {self.token}"}) as client:
            try:
                while not self.stop.is_set():
                    started = time.monotonic()
                    with self.lock:
                        self.wake.clear()
                        mode = self.mode
                    status, reason = auto_status(self.game_names, self.threshold) if mode == "auto" else (mode, "Manual override")
                    if status == "online":
                        try:
                            key = os.getenv("LLM_API_KEY", "")
                            health = client.get(self.local_url + "/v1/models",
                                                headers={"Authorization": f"Bearer {key}" if key else ""})
                            health.raise_for_status()
                            models = {item["id"] for item in health.json().get("data", [])}
                            if not models or (os.getenv("LLM_MODEL") and os.environ["LLM_MODEL"] not in models):
                                raise ValueError("No models installed")
                        except (httpx.HTTPError, ValueError, AttributeError, KeyError, TypeError):
                            # Stop advertising capacity while the inference service is unavailable.
                            with self.lock:
                                self.last = None
                                self.last_error = "Inference service unavailable"
                            log.warning("Inference server unavailable; withholding heartbeat.")
                            self.wake.wait(HEARTBEAT_SECONDS)
                            continue
                    with self.lock:
                        # A console command arriving during detection takes precedence immediately.
                        if self.mode != mode:
                            continue
                    payload = {"node_id": self.node_id, "name": self.name, "gpu_model": self.gpu, "status": status}
                    try:
                        if self.remote:
                            response = client.post(self.gateway + "/api/nodes/poll", json=payload, timeout=9)
                        else:
                            payload["endpoint_url"] = self.endpoint
                            response = client.post(self.gateway + "/api/nodes/heartbeat", json=payload)
                        response.raise_for_status()
                        if self.remote and response.status_code == 200:
                            job = response.json()
                            if not isinstance(job, dict) or not re.fullmatch("[a-f0-9]{32}", str(job.get("job_id"))):
                                raise ValueError("Invalid job ID")
                            allowed = (status == "online" and self.mode == mode and not self.wake.is_set()
                                       and not (self.generation and self.generation.is_alive()))
                            if allowed:
                                self.generation = threading.Thread(target=self.complete_remote, args=(job, True), daemon=True)
                                self.generation.start()
                            else:
                                self.complete_remote(job, False)
                        with self.lock:
                            self.last = status
                            self.last_heartbeat = time.monotonic()
                            self.last_error = None
                        log.info("Heartbeat accepted: %s (%s).", status, reason)
                        if self.remote and status == "online":
                            continue
                    except ValueError:
                        log.warning("Invalid coordinator response. Retrying.")
                    except httpx.HTTPStatusError as exc:
                        with self.lock:
                            self.last = None
                            self.last_error = f"Heartbeat rejected (HTTP {exc.response.status_code})"
                        log.warning("Heartbeat rejected with HTTP %s. Check the token and allowed endpoint IP.", exc.response.status_code)
                    except httpx.RequestError as exc:
                        with self.lock:
                            self.last = None
                            self.last_error = "Gateway unreachable"
                        log.warning("Gateway unreachable (%s); retrying.", type(exc).__name__)
                    self.wake.wait(max(0, HEARTBEAT_SECONDS - (time.monotonic() - started)))
            except KeyboardInterrupt:
                self.stop.set()
            finally:
                log.info("Worker stopped. The gateway will mark this node offline after 30 seconds without heartbeats.")


def main():
    parser = argparse.ArgumentParser(description="SquadAI inference node worker")
    parser.add_argument("--env", type=Path, default=ROOT / ".env", help="Path to the worker environment file")
    parser.add_argument("--mode", choices=["auto", "online", "in_game"], default="auto", help="Initial availability mode")
    args = parser.parse_args()
    load_dotenv(args.env)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        Worker(args.mode).run()
    except ValueError as exc:
        log.error("Configuration error: %s", exc)
        raise SystemExit(2) from None


if __name__ == "__main__":
    main()
