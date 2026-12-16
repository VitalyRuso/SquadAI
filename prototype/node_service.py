"""User-level background node, with private file controls and native login startup."""

from contextlib import contextmanager
import csv
import errno
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import platform
import plistlib
import re
import signal
import subprocess
import sys
import threading
import time
import urllib.request
import xml.etree.ElementTree as ET

import setup_node as setup
from node_config import load_json, private_permissions, private_write, validate_invite, validate_request

MODES = {"auto", "online", "in_game"}
log = logging.getLogger("squadai.service")


def identity():
    request = validate_request(load_json(setup.STATE / "request.json"))
    invite = validate_invite(load_json(setup.STATE / "invite.json"), request)
    if invite["version"] == 1 and not (setup.STATE / "id_ed25519").is_file():
        raise ValueError("Node private key is missing. Rerun setup.")
    return request, invite


def settings():
    value = load_json(setup.STATE / "service.json")
    if (type(value.get("version")) is not int or value["version"] != 1
            or not isinstance(value.get("mode"), str) or value["mode"] not in MODES
            or any(type(value.get(k)) is not bool for k in ("pause_on_battery", "autostart", "stop_requested"))
            or not isinstance(value.get("path"), str) or any(c in value["path"] for c in "\r\n\0")):
        raise ValueError("Invalid background settings. Rerun the guided setup.")
    return value


def save_settings(value):
    private_write(setup.STATE / "service.json", json.dumps(value, indent=2) + "\n")


def configure(mode, pause_on_battery, autostart):
    save_settings({"version": 1, "mode": mode, "pause_on_battery": pause_on_battery,
                   "autostart": autostart, "stop_requested": False, "path": os.environ.get("PATH", "")})


@contextmanager
def node_lock():
    path = setup.STATE / "node.lock"
    fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
    with os.fdopen(fd, "r+b") as stream:
        if not path.stat().st_size:
            private_permissions(path)
            stream.write(b"0")
            stream.flush()
        stream.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            if exc.errno in {errno.EACCES, errno.EAGAIN, errno.EDEADLK}:
                raise BlockingIOError("This node is already running.") from None
            raise
        try:
            yield
        finally:
            if os.name == "nt":
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream, fcntl.LOCK_UN)


def running():
    if not (setup.STATE / "node.lock").exists():
        return False
    try:
        with node_lock():
            return False
    except BlockingIOError:
        return True


def effective_mode(value, battery):
    if value["pause_on_battery"] and battery is not None and not battery.power_plugged:
        return "in_game", "Paused while running on battery"
    return value["mode"], "Saved sharing policy"


def unit_quote(value, command=False):
    value = str(value)
    if any(ord(c) < 32 for c in value):
        raise ValueError("Service paths must not contain control characters.")
    value = value.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%")
    return '"' + (value.replace("$", "$$") if command else value) + '"'


def service_definition(system, name, python, autostart, *, sid=None):
    script = setup.ROOT / "setup_node.py"
    if system == "Linux":
        return ("[Unit]\nDescription=SquadAI inference node\nAfter=network-online.target\n"
                "\n[Service]\nType=simple\n"
                f"ExecStart={unit_quote(python, True)} {unit_quote(script, True)} --service\n"
                "Restart=on-failure\nRestartSec=30\nTimeoutStopSec=25\nKillMode=mixed\n"
                "UMask=0077\nNice=10\n\n[Install]\nWantedBy=default.target\n")
    if system == "Darwin":
        return plistlib.dumps({"Label": name, "ProgramArguments": [str(python), str(script), "--service"],
            "WorkingDirectory": str(setup.ROOT), "RunAtLoad": True,
            "KeepAlive": {"SuccessfulExit": False}, "ThrottleInterval": 30, "ProcessType": "Background",
            "StandardOutPath": "/dev/null", "StandardErrorPath": "/dev/null"}).decode()
    if system != "Windows" or not sid:
        raise ValueError("Unsupported system or missing Windows user identity.")
    namespace = "http://schemas.microsoft.com/windows/2004/02/mit/task"
    ET.register_namespace("", namespace)
    task = ET.Element("Task", {"xmlns": namespace, "version": "1.2"})
    if autostart:
        trigger = ET.SubElement(ET.SubElement(task, "Triggers"), "LogonTrigger")
        ET.SubElement(trigger, "Enabled").text = "true"
        ET.SubElement(trigger, "UserId").text = sid
    principal = ET.SubElement(ET.SubElement(task, "Principals"), "Principal", {"id": "Author"})
    for key, value in (("UserId", sid), ("LogonType", "InteractiveToken"), ("RunLevel", "LeastPrivilege")):
        ET.SubElement(principal, key).text = value
    options = ET.SubElement(task, "Settings")
    for key, value in (("MultipleInstancesPolicy", "IgnoreNew"), ("DisallowStartIfOnBatteries", "false"),
                       ("StopIfGoingOnBatteries", "false"), ("Hidden", "true"), ("ExecutionTimeLimit", "PT0S")):
        ET.SubElement(options, key).text = value
    restart = ET.SubElement(options, "RestartOnFailure")
    ET.SubElement(restart, "Interval").text = "PT1M"
    ET.SubElement(restart, "Count").text = "3"
    action = ET.SubElement(ET.SubElement(task, "Actions", {"Context": "Author"}), "Exec")
    pythonw = Path(python).with_name("pythonw.exe")
    ET.SubElement(action, "Command").text = str(pythonw if pythonw.is_file() else python)
    ET.SubElement(action, "Arguments").text = subprocess.list2cmdline([str(script), "--service"])
    ET.SubElement(action, "WorkingDirectory").text = str(setup.ROOT)
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(task, encoding="unicode")


def job():
    request, _ = identity()
    name = "squadai-node-" + request["node_id"]
    system = platform.system()
    if system == "Linux":
        path = Path.home() / ".config/systemd/user" / (name + ".service")
    elif system == "Darwin":
        path = (Path.home() / "Library/LaunchAgents" if settings()["autostart"] else setup.STATE) / (name + ".plist")
    elif system == "Windows":
        path = setup.STATE / "scheduled-task.xml"
    else:
        raise ValueError("Supported systems: Linux, Windows and macOS.")
    return system, name, path


def run_command(args, check=True):
    result = subprocess.run(args, capture_output=True, text=True, errors="replace", timeout=30)
    if check and result.returncode:
        raise ValueError(f"Service command {args[0]} failed: {result.stderr.strip() or result.stdout.strip()}")
    return result


def install():
    value = settings()
    system, name, path = job()
    python = setup.VENV / ("Scripts/python.exe" if system == "Windows" else "bin/python")
    if not python.is_file():
        raise ValueError("Worker environment is missing. Rerun setup.")
    if run_command([str(python), "-c", "import httpx, dotenv, psutil"], check=False).returncode:
        raise ValueError("Worker dependencies are missing. Rerun guided setup before starting in the background.")
    sid = None
    if system == "Windows":
        raw = run_command(["whoami", "/user", "/fo", "csv", "/nh"]).stdout
        sid = next(csv.reader([raw.strip()]))[1]
        if not re.fullmatch(r"S-1-[0-9-]+", sid):
            raise ValueError("Cannot determine the current Windows user SID.")
    path.parent.mkdir(parents=True, exist_ok=True)
    private_write(path, service_definition(system, name, python, value["autostart"], sid=sid))
    if system == "Linux":
        run_command(["systemctl", "--user", "daemon-reload"])
        run_command(["systemctl", "--user", "enable" if value["autostart"] else "disable", path.name])
    elif system == "Windows":
        run_command(["schtasks", "/Create", "/TN", name, "/XML", str(path), "/F"])
    else:
        # Only the LaunchAgents location is loaded automatically at future logins.
        for old in (setup.STATE / path.name, Path.home() / "Library/LaunchAgents" / path.name):
            if old != path:
                old.unlink(missing_ok=True)
    return system, name, path


def start():
    if running():
        raise ValueError("This node is already running. Use --status or --stop first.")
    value = settings()
    value["stop_requested"] = False
    save_settings(value)
    system, name, path = install()
    started_at = time.time()
    if system == "Linux":
        run_command(["systemctl", "--user", "start", path.name])
    elif system == "Darwin":
        domain = f"gui/{os.getuid()}"
        run_command(["launchctl", "bootout", f"{domain}/{name}"], check=False)
        run_command(["launchctl", "bootstrap", domain, str(path)])
    else:
        run_command(["schtasks", "/Run", "/TN", name])
    for _ in range(40):
        status = setup.STATE / "service-status.json"
        if running() and status.exists() and load_json(status).get("updated_at", 0) >= started_at:
            print("Background node started. You can close this terminal. Use --status, --mode in_game, --mode auto or --stop.")
            return
        time.sleep(.25)
    raise ValueError("The background process did not become ready. Check service.log and the OS service status.")


def stop():
    value = settings()
    value["stop_requested"] = True
    save_settings(value)
    deadline = time.monotonic() + 20
    while running() and time.monotonic() < deadline:
        time.sleep(.25)
    system, name, path = job()
    if system == "Linux":
        run_command(["systemctl", "--user", "stop", path.name], check=False)
    elif system == "Darwin":
        run_command(["launchctl", "bootout", f"gui/{os.getuid()}/{name}"], check=False)
    else:
        run_command(["schtasks", "/End", "/TN", name], check=False)
    if running():
        raise ValueError("The node has not stopped; inspect service.log before making another connection.")


def uninstall():
    stop()
    system, name, path = job()
    if system == "Linux":
        run_command(["systemctl", "--user", "disable", path.name], check=False)
        path.unlink(missing_ok=True)
        run_command(["systemctl", "--user", "daemon-reload"])
    elif system == "Darwin":
        path.unlink(missing_ok=True)
    else:
        run_command(["schtasks", "/Delete", "/TN", name, "/F"])
        path.unlink(missing_ok=True)
    value = settings()
    value["autostart"] = False
    save_settings(value)
    print("Background startup removed. Node keys, invitation and models were preserved.")


def write_status(state, reason, **extra):
    private_write(setup.STATE / "service-status.json", json.dumps({"pid": os.getpid(), "state": state,
        "reason": reason, "updated_at": time.time(), **extra}) + "\n")


def serve():
    # Dependencies are needed only by the installed .venv runtime, not by setup commands.
    import psutil
    sys.path.insert(0, str(setup.ROOT / "node-worker"))
    from worker import Worker
    from distributed import active_session, DIST_PORT
    if os.name != "nt":
        os.umask(0o077)
    handler = RotatingFileHandler(setup.STATE / "service.log", maxBytes=1024 * 1024, backupCount=2, encoding="utf-8")
    private_permissions(setup.STATE / "service.log")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logging.getLogger().addHandler(handler)
    logging.getLogger().setLevel(logging.INFO)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    stop_event = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop_event.set())
    signal.signal(signal.SIGINT, lambda *_: stop_event.set())
    def controls():
        while not stop_event.wait(1):
            try:
                if settings()["stop_requested"]:
                    stop_event.set()
            except (OSError, ValueError):
                log.error("Cannot read sharing policy; stopping the node.")
                stop_event.set()
    with node_lock():
        value = settings()
        value["stop_requested"] = False
        save_settings(value)
        os.environ["PATH"] = value["path"]
        request, invite = identity()
        threading.Thread(target=controls, daemon=True).start()
        delay = 2
        try:
            while not stop_event.is_set():
                children = []
                worker = thread = None
                gateway_port = payload = None
                try:
                    write_status("connecting", "Preparing local model and private connection")
                    # No download or package installation is permitted in the background.
                    session = active_session()
                    with open(os.devnull, "w") as sink:
                        if not session:
                            setup.ensure_ollama(children, sink, interactive=False, stop=stop_event)
                            setup.verify_local_model()
                        gateway_port, tunnel, payload = setup.connect_node(
                            invite, request, children, sink, stop=stop_event, distributed=bool(session))
                    os.environ.update(setup.worker_environment(invite, request, gateway_port))
                    if session:
                        os.environ.update(LOCAL_LLM_URL=f"http://127.0.0.1:{DIST_PORT}", LLM_MODEL=session["model"],
                                          NODE_NAME=request["name"][:52] + " · Distribuido " + session["weights"])
                    worker = Worker("in_game")
                    def run_worker():
                        try:
                            worker.run(console=False)
                        except Exception:
                            log.exception("Worker stopped unexpectedly")
                    thread = threading.Thread(target=run_worker, daemon=True)
                    thread.start()
                    connected_at = time.monotonic()
                    stable_since = connected_at
                    last_status = None
                    while not stop_event.is_set() and (tunnel is None or tunnel.poll() is None) and thread.is_alive():
                        if active_session() != session:
                            break
                        value = settings()
                        if time.monotonic() - stable_since >= 30:
                            delay = 2
                        try:
                            battery = psutil.sensors_battery() if value["pause_on_battery"] else None
                            mode, reason = effective_mode(value, battery)
                        except (OSError, psutil.Error):
                            mode, reason = "in_game", "Battery state unavailable; sharing paused"
                        if worker.mode != mode:
                            worker.set_mode(mode)
                        with worker.lock:
                            availability = worker.last if worker.last_heartbeat and time.monotonic() - worker.last_heartbeat < 30 else None
                            reason = worker.last_error or reason
                        current = (availability, mode, reason)
                        if current != last_status or time.monotonic() - connected_at >= 10:
                            write_status("connected", reason, mode=value["mode"], effective_mode=mode,
                                         availability=availability, node_id=request["node_id"])
                            last_status = current
                            connected_at = time.monotonic()
                        stop_event.wait(1)
                    if active_session() != session:
                        continue
                    if not stop_event.is_set():
                        raise OSError("Private connection or worker lost; reconnecting")
                except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
                    log.warning("Node connection unavailable: %s", exc)
                    write_status("reconnecting", str(exc))
                finally:
                    worker_hung = False
                    if worker:
                        worker.stop.set()
                        worker.wake.set()
                        if thread:
                            thread.join(timeout=10)
                            worker_hung = thread.is_alive()
                    if payload is not None and invite["version"] == 2:
                        try:
                            setup.pause_remote(invite, payload)
                        except (OSError, ValueError):
                            pass
                    elif gateway_port is not None:
                        try:
                            probe = urllib.request.Request(f"http://127.0.0.1:{gateway_port}/api/nodes/heartbeat",
                                data=json.dumps(payload).encode(), headers={"Content-Type": "application/json",
                                "Authorization": "Bearer " + invite["worker_token"]})
                            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(probe, timeout=2):
                                pass
                        except OSError:
                            pass
                    setup.stop_children(children)
                    if worker_hung:
                        raise RuntimeError("Worker did not stop; refusing a duplicate connection")
                if not stop_event.is_set():
                    stop_event.wait(delay)
                    delay = min(delay * 2, 60)
        finally:
            stop_event.set()
            write_status("stopped", "Background node stopped")
            log.info("Background node stopped")
            logging.getLogger().removeHandler(handler)
            handler.close()
    return 0


def command(args):
    try:
        if args.service:
            return serve()
        if args.status:
            active = running()
            value = load_json(setup.STATE / "service-status.json") if (setup.STATE / "service-status.json").exists() else {}
            print("Node process:", "running" if active else "stopped")
            print("State:", value.get("state", "not configured") if active else "stopped")
            if active:
                print("Reason:", value.get("reason", "Waiting for startup"))
                print("Availability:", value.get("availability") or "waiting for heartbeat")
            if (setup.STATE / "service.json").exists():
                value = settings()
                print("Saved mode:", value["mode"], "| Pause on battery:", value["pause_on_battery"], "| Start at login:", value["autostart"])
            print("Log:", setup.STATE / "service.log")
        elif args.mode or args.battery:
            value = settings()
            if args.mode:
                value["mode"] = args.mode
            else:
                value["pause_on_battery"] = args.battery == "pause"
            save_settings(value)
            print("Saved sharing mode:", value["mode"], "| Pause on battery:", value["pause_on_battery"])
        elif args.stop:
            stop()
            print("Node stopped. Login startup preference was preserved.")
        elif args.autostart:
            was_running = running()
            if was_running:
                stop()
            value = settings()
            value["autostart"] = args.autostart == "enable"
            save_settings(value)
            install()
            if was_running:
                start()
            print("Start at login:", value["autostart"])
        elif args.uninstall_service:
            uninstall()
        elif args.background:
            identity()
            if not (setup.STATE / "service.json").exists():
                configure(setup.choose_mode(), setup.confirm("Pause sharing when on battery?", default="y"),
                          setup.confirm("Start SquadAI whenever you log in?"))
            start()
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        print(f"Node service: {exc}", file=sys.stderr)
        return 1
    return 0
