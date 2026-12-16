"""Interactive node setup for Linux, Windows and macOS. Python 3.11+ only."""

import argparse
import http.client
import json
import os
from pathlib import Path
import platform
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
import venv

from node_config import MODEL, PUBLIC_GATEWAY, load_json, private_permissions, private_write, public_key, ssh_command, validate_invite, validate_request

ROOT = Path(__file__).resolve().parent
STATE = ROOT / "data" / "node"
VENV = ROOT.parent / ".venv"
OLLAMA = "http://127.0.0.1:11434"


def ask(message, default=""):
    answer = input(message + (f" [{default}]" if default else "") + ": ").strip()
    return answer or default


def confirm(message, default="n"):
    return ask(message + " (y/n)", default).lower() in {"y", "yes", "s", "si", "sí"}


def local_api(path, body=None, timeout=5):
    request = urllib.request.Request(OLLAMA + path, data=None if body is None else json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
    # Local configuration must not send requests through system HTTP proxies.
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=timeout) as response:
        result = json.load(response)
    if not isinstance(result, dict):
        raise ValueError("Ollama returned unexpected data. Check its installed version.")
    return result


def prerequisites(remote=False):
    if sys.version_info < (3, 11):
        raise ValueError("Python 3.11+ is required. Install it, then rerun this command.")
    if platform.system() not in {"Linux", "Windows", "Darwin"}:
        raise ValueError("Supported systems: Linux, Windows and macOS.")
    tools = ("ollama",) if remote else ("ssh", "ssh-keygen", "ollama")
    missing = [name for name in tools if not shutil.which(name)]
    if missing:
        raise ValueError("Missing: " + ", ".join(missing) + ". Install the missing tools and rerun setup. Ollama: https://ollama.com/download")
    print(f"System: {platform.system()} {platform.machine()} | Python {platform.python_version()}")


def ensure_ollama(children, log, *, interactive=True, stop=None):
    try:
        local_api("/api/version")
        return
    except (OSError, ValueError):
        if interactive and not confirm("Ollama is not responding. Start it on localhost for this session?"):
            raise ValueError("Start Ollama, then rerun setup.")
    env = {**os.environ, "OLLAMA_HOST": "127.0.0.1:11434", "OLLAMA_NO_CLOUD": "1", "OLLAMA_KEEP_ALIVE": "2m"}
    child = subprocess.Popen(["ollama", "serve"], env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log)
    children.append(child)
    for _ in range(50):
        if (stop is not None and stop.is_set()) or child.poll() is not None:
            break
        try:
            local_api("/api/version")
            return
        except (OSError, ValueError):
            time.sleep(.2)
    raise ValueError("Ollama could not start. Inspect data/node/setup.log.")


def prepare_model():
    installed = {item["name"] for item in local_api("/api/tags")["models"]}
    if MODEL not in installed:
        if "qwen3.5:9b" not in installed:
            if not confirm("Download Qwen3.5-9B (several GB)? GPU memory and speed depend on your hardware"):
                raise ValueError(f"Install {MODEL} first, then rerun setup. No download was started.")
            subprocess.run(["ollama", "pull", "qwen3.5:9b"], check=True)
        subprocess.run(["ollama", "create", MODEL, "-f", str(ROOT / "Modelfile")], check=True)
    verify_local_model()
    if not confirm("Run a short local response to check the model and inspect CPU/GPU usage?"):
        raise ValueError("A successful local model check is required before requesting node access.")
    result = local_api("/api/chat", {"model": MODEL, "messages": [{"role": "user", "content": "Say OK."}],
                                    "stream": False, "think": False, "options": {"num_predict": 32}}, timeout=180)
    if not result.get("message", {}).get("content", "").strip():
        raise ValueError("The local model did not return text.")
    subprocess.run(["ollama", "ps"], check=True)
    print("The PROCESSOR column above reports CPU, GPU or mixed execution. This is measured, not inferred from the OS.")


def verify_local_model():
    info = local_api("/api/show", {"model": MODEL})
    if info.get("remote_host") or info.get("remote_model") or info.get("model_info", {}).get("general.architecture") != "qwen35":
        raise ValueError("This pilot requires a local Qwen3.5 model; cloud models or other architectures are not accepted.")
    if not re.search(r"(?m)^\s*num_ctx\s+8192\s*$", info.get("parameters", "")):
        raise ValueError("The local model must be configured with num_ctx 8192 to match the coordinator. Recreate it using prototype/Modelfile.")


def prepare_request():
    request_path = STATE / "request.json"
    if request_path.exists():
        request = validate_request(load_json(request_path))
        if request["version"] != 1:
            raise ValueError("This is an HTTPS node. Use --run to reconnect.")
        if public_key((STATE / "id_ed25519.pub").read_text()) != public_key(request["public_key"]):
            raise ValueError("Saved request does not match this node's public key.")
        if not (STATE / "id_ed25519").is_file():
            raise ValueError("This node's private key is missing. Do not copy another machine's invitation.")
        return request
    private_exists = (STATE / "id_ed25519").is_file()
    public_exists = (STATE / "id_ed25519.pub").is_file()
    if private_exists != public_exists:
        raise ValueError("Partial key setup found. Preserve the existing keys and inspect data/node before retrying.")
    node_id = "node-" + uuid.uuid4().hex[:16]
    if not private_exists:
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", node_id,
                        "-f", str(STATE / "id_ed25519")], check=True)
    private_permissions(STATE / "id_ed25519")
    request = {"version": 1, "node_id": node_id, "name": ask("Node display name", socket.gethostname()),
               "gpu_label": ask("Hardware label (use CPU if not GPU accelerated)", platform.machine()),
               "model": MODEL, "public_key": public_key((STATE / "id_ed25519.pub").read_text())}
    validate_request(request)
    private_write(request_path, json.dumps(request, indent=2) + "\n")
    return request


def remote_request(invite):
    path = STATE / "request.json"
    if path.exists():
        request = load_json(path)
        validate_invite(invite, request)
        return request
    request = {"version": 2, "model": MODEL, "node_id": invite.get("node_id"),
               "name": ask("Node display name", socket.gethostname()),
               "gpu_label": ask("Hardware label (use CPU if not GPU accelerated)", platform.machine())}
    validate_invite(invite, request)
    return request


def install_worker():
    python = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    approved_install = False
    if not python.is_file():
        if not confirm("Create this repo's .venv and install worker dependencies from PyPI?"):
            raise ValueError("Worker dependencies were not installed.")
        venv.EnvBuilder(with_pip=True).create(VENV)
        approved_install = True
    ready = subprocess.run([str(python), "-c", "import httpx, dotenv, psutil"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
    if not ready:
        if not approved_install and not confirm("Install the missing worker dependencies into .venv from PyPI?"):
            raise ValueError("Worker dependencies were not installed.")
        subprocess.run([str(python), "-m", "pip", "install", "-r", str(ROOT / "node-worker" / "requirements.txt")], check=True)
    return python


def stop_children(children):
    for child in reversed(children):
        if child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


def pause_remote(invite, payload):
    connection = http.client.HTTPSConnection(PUBLIC_GATEWAY.removeprefix("https://"), timeout=5)
    try:
        connection.request("POST", "/api/nodes/poll", json.dumps(payload).encode(),
                           {"Content-Type": "application/json", "Authorization": "Bearer " + invite["worker_token"]})
        response = connection.getresponse()
        if response.status != 204:
            raise ValueError(f"Remote admission failed (HTTP {response.status}). Check the invitation and coordinator.")
    except http.client.HTTPException as exc:
        raise OSError("Remote coordinator connection failed.") from exc
    finally:
        connection.close()


def connect_node(invite, request, children, log, stop=None, distributed=False):
    if invite["version"] == 2:
        payload = {"node_id": request["node_id"], "name": request["name"], "gpu_model": request["gpu_label"],
                   "status": "in_game"}
        pause_remote(invite, payload)
        return None, None, payload
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        local_port = sock.getsockname()[1]
    host = invite["ssh_host"] if invite["ssh_port"] == 22 else f"[{invite['ssh_host']}]:{invite['ssh_port']}"
    private_write(STATE / "known_hosts", host + " " + public_key(invite["host_key"]) + "\n")
    private_write(STATE / "ssh_config", "")
    tunnel = subprocess.Popen(ssh_command(invite, STATE, local_port, distributed), stdin=subprocess.DEVNULL, stdout=log, stderr=log)
    children.append(tunnel)
    payload = {"node_id": request["node_id"], "name": request["name"], "gpu_model": request["gpu_label"],
               "endpoint_url": f"http://127.0.0.1:{invite['remote_port']}", "status": "in_game"}
    # Check admission while paused, before starting to advertise computation.
    for _ in range(40):
        if stop is not None and stop.is_set():
            raise InterruptedError("Node is stopping.")
        if tunnel.poll() is not None:
            raise ValueError("SSH connection failed. Check setup.log, the pinned host key and private network reachability.")
        try:
            probe = urllib.request.Request(f"http://127.0.0.1:{local_port}/api/nodes/heartbeat",
                data=json.dumps(payload).encode(), headers={"Content-Type": "application/json",
                "Authorization": "Bearer " + invite["worker_token"]})
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(probe, timeout=3) as response:
                if response.status == 200:
                    break
        except urllib.error.HTTPError as exc:
            raise ValueError(f"Coordinator rejected node admission (HTTP {exc.code}); ask its administrator to check this invitation.") from exc
        except OSError:
            time.sleep(.25)
    else:
        raise ValueError("The private coordinator connection did not become ready.")
    return local_port, tunnel, payload


def choose_mode():
    manual = platform.system() == "Darwin" or (platform.system() == "Linux" and not shutil.which("nvidia-smi"))
    if manual:
        print("GPU metrics are limited on this system. Auto uses known game-process names; unknown games may be missed. Sharing defaults to paused; choose auto or online explicitly to contribute.")
    mode = ask("Sharing mode: auto, online (manual), in_game (paused)", "in_game" if manual else "auto")
    if mode not in {"auto", "online", "in_game"}:
        raise ValueError("Invalid sharing mode.")
    return mode


def worker_environment(invite, request, local_port):
    remote = invite["version"] == 2
    return {"AUTH_TOKEN": invite["worker_token"], "GATEWAY_URL": PUBLIC_GATEWAY if remote else f"http://127.0.0.1:{local_port}",
              "LOCAL_LLM_URL": OLLAMA, "NODE_ENDPOINT_URL": "pull" if remote else f"http://127.0.0.1:{invite['remote_port']}",
              "NODE_ID": request["node_id"],
              "NODE_NAME": request["name"], "GPU_MODEL": request["gpu_label"], "LLM_MODEL": MODEL, "LLM_API_KEY": ""}


def run_node(invite, request, python, children, log):
    local_port, tunnel, payload = connect_node(invite, request, children, log)
    mode = choose_mode()
    config = worker_environment(invite, request, local_port)
    worker = subprocess.Popen([str(python), str(ROOT / "node-worker" / "worker.py"), "--mode", mode],
                              env={**os.environ, **config})
    children.append(worker)
    print("Node connected. Keep this terminal open. Worker commands: status, auto, online, in_game, quit. Ctrl+C stops this session.")
    while worker.poll() is None:
        if tunnel is not None and tunnel.poll() is not None:
            raise ValueError("SSH connection was lost; the worker is stopping. Rerun --run to reconnect.")
        time.sleep(.5)
    if invite["version"] == 2:
        try:
            pause_remote(invite, payload)
        except (OSError, ValueError):
            print("Unable to notify coordinator. Availability expires within 30 seconds.")
    if worker.returncode:
        raise ValueError(f"Worker stopped with exit code {worker.returncode}.")


def main():
    parser = argparse.ArgumentParser(description="Guided SquadAI node setup (Linux, Windows, macOS)")
    parser.add_argument("--invite", type=Path, help="Private invitation returned by the coordinator administrator")
    parser.add_argument("--run", action="store_true", help="Reconnect an already approved node")
    parser.add_argument("--check", action="store_true", help="Check prerequisites and local models without changing setup")
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--background", action="store_true", help="Start the approved node without keeping this terminal open")
    actions.add_argument("--status", action="store_true", help="Show background node status")
    actions.add_argument("--stop", action="store_true", help="Stop the background node for this session")
    actions.add_argument("--mode", choices=["auto", "online", "in_game"], help="Change the saved sharing mode")
    actions.add_argument("--battery", choices=["pause", "share"], help="Choose whether battery operation pauses sharing")
    actions.add_argument("--autostart", choices=["enable", "disable"], help="Enable or disable start at user login")
    actions.add_argument("--uninstall-service", action="store_true", help="Remove background startup, preserving keys and models")
    actions.add_argument("--service", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if any((args.background, args.status, args.stop, args.mode, args.battery, args.autostart, args.uninstall_service, args.service)):
        import node_service
        return node_service.command(args)
    children = []
    try:
        if args.invite and args.run:
            raise ValueError("Use --invite for enrollment or --run to reconnect.")
        supplied = load_json(args.invite.expanduser()) if args.invite else None
        if args.run:
            supplied = load_json(STATE / "invite.json")
        remote = supplied is not None and supplied.get("version") == 2
        prerequisites(remote)
        if args.check:
            installed = local_api("/api/tags")
            print("Local models:", ", ".join(item["name"] for item in installed["models"]) or "none")
            print("Model required by this pilot:", MODEL)
            return
        STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
        import node_service
        if node_service.running():
            raise ValueError("This node is already running. Use --status or --stop before opening another session.")
        log_path = STATE / "setup.log"
        if not log_path.exists():
            private_write(log_path, "")
        with log_path.open("a", encoding="utf-8") as log:
            ensure_ollama(children, log)
            if args.run:
                request = validate_request(load_json(STATE / "request.json"))
                invite = validate_invite(supplied, request)
                if not remote and not (STATE / "id_ed25519").is_file():
                    raise ValueError("Node private key is missing.")
                if MODEL not in {item["name"] for item in local_api("/api/tags")["models"]}:
                    raise ValueError("The required model is no longer installed. Rerun setup.")
                verify_local_model()
            else:
                print("This node may process other members' prompts and conversation history. Operators of inference PCs can inspect that content.")
                print("While sharing, members can see system load, memory, GPU temperature and SquadAI activity.")
                prepare_model()
                if remote:
                    invite = supplied
                    request = remote_request(invite)
                    print(f"Coordinator: {PUBLIC_GATEWAY} | Node: {request['node_id']} | Outgoing HTTPS only")
                else:
                    request = prepare_request()
                    if supplied is None:
                        print(f"Send only this public request to your coordinator administrator: {STATE / 'request.json'}")
                        print("Never send id_ed25519. The returned invite is private. The SSH host must be reachable over your LAN or private VPN.")
                        invitation = ask("SSH invitation JSON path (Enter to stop here and resume later)")
                        if not invitation:
                            return
                        supplied = load_json(Path(invitation).expanduser())
                    invite = validate_invite(supplied, request)
                    print(f"Coordinator: {invite['ssh_user']}@{invite['ssh_host']}:{invite['ssh_port']} | Node: {invite['node_id']}")
                if not confirm("Trust this administrator-issued invitation and allow this coordinator to use your local model?"):
                    raise ValueError("Invitation was not accepted. No coordinator connection was opened.")
                if remote:
                    private_write(STATE / "request.json", json.dumps(request, indent=2) + "\n")
                private_write(STATE / "invite.json", json.dumps(invite, indent=2) + "\n")
            python = install_worker()
            if confirm("Run this node in the background so you can close the terminal?"):
                with node_service.node_lock():
                    connect_node(invite, request, children, log)
                    mode = choose_mode()
                    on_battery = confirm("Pause sharing when running on battery? Recommended for laptops", default="y")
                    autostart = confirm("Start SquadAI in the background whenever you log in?")
                    node_service.configure(mode, on_battery, autostart)
                    stop_children(children)
                node_service.start()
            else:
                with node_service.node_lock():
                    run_node(invite, request, python, children, log)
    except KeyboardInterrupt:
        print("\nStopping this node session.")
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError) as exc:
        print(f"Setup stopped: {exc}", file=sys.stderr)
        return 1
    finally:
        stop_children(children)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
