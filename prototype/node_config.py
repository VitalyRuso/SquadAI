"""Shared, standard-library-only validation for node onboarding files."""

import base64
import csv
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

MODEL = "squadai-qwen3.5:9b-8k"
GATEWAY_PORT = 8766
DIST_PORT = 11439
PUBLIC_GATEWAY = "https://squadai-network.pages.dev"


def load_json(path):
    with Path(path).open("rb") as stream:
        raw = stream.read(65537)
    if len(raw) > 65536:
        raise ValueError("Configuration exceeds 64 KiB.")
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("Expected a JSON object.")
    return value


def public_key(value):
    if not isinstance(value, str):
        raise ValueError("Invalid public key.")
    parts = value.split()
    if len(parts) < 2 or parts[0] != "ssh-ed25519":
        raise ValueError("An Ed25519 public key is required.")
    raw = base64.b64decode(parts[1], validate=True)
    if len(raw) != 51 or raw[:19] != b"\x00\x00\x00\x0bssh-ed25519\x00\x00\x00\x20":
        raise ValueError("Invalid Ed25519 public key.")
    return "ssh-ed25519 " + parts[1]


def validate_request(value):
    if (type(value.get("version")) is not int or value["version"] not in (1, 2)
            or not isinstance(value.get("node_id"), str)
            or not re.fullmatch(r"[a-zA-Z0-9_.-]{1,80}", value["node_id"])):
        raise ValueError("Invalid request version or node ID.")
    for key in ("name", "gpu_label"):
        text = value.get(key)
        if not isinstance(text, str) or not text.strip() or len(text) > 100 or any(ord(c) < 32 for c in text):
            raise ValueError(f"Invalid {key}.")
    if value.get("model") != MODEL:
        raise ValueError(f"This pilot requires {MODEL}.")
    if value["version"] == 1:
        public_key(value.get("public_key", ""))
    return value


def validate_invite(value, request):
    validate_request(request)
    if not isinstance(value.get("worker_token"), str) or not re.fullmatch(r"[a-zA-Z0-9_-]{32,128}", value["worker_token"]):
        raise ValueError("Invalid node credential.")
    if (type(value.get("version")) is not int or value["version"] != request["version"]
            or value.get("node_id") != request["node_id"] or value.get("model") != MODEL):
        raise ValueError("The invitation belongs to another node or model.")
    if value["version"] == 2:
        if value.get("gateway") != PUBLIC_GATEWAY:
            raise ValueError("Unexpected remote coordinator.")
        return value
    if public_key(value.get("public_key", "")) != public_key(request["public_key"]):
        raise ValueError("The invitation belongs to another node key.")
    if not isinstance(value.get("ssh_host"), str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.:-]{0,252}", value["ssh_host"]):
        raise ValueError("Invalid SSH hostname. Use an IP address or DNS name without a URL.")
    if not isinstance(value.get("ssh_user"), str) or not re.fullmatch(r"[a-z_][a-z0-9_-]{0,31}", value["ssh_user"]):
        raise ValueError("Invalid SSH user.")
    for key in ("ssh_port", "remote_port"):
        port = value.get(key)
        if type(port) is not int or not (1 if key == "ssh_port" else 1024) <= port <= 65535:
            raise ValueError(f"Invalid {key}.")
    public_key(value.get("host_key", ""))
    return value


def private_permissions(path):
    path = Path(path)
    if os.name == "nt":
        output = subprocess.check_output(["whoami", "/user", "/fo", "csv", "/nh"], text=True)
        sid = next(csv.reader([output.strip()]))[1]
        if not re.fullmatch(r"S-1-[0-9-]+", sid):
            raise ValueError("Cannot determine Windows user SID.")
        subprocess.run(["icacls", str(path), "/inheritancelevel:r", "/grant:r", f"*{sid}:F"],
                       check=True, stdout=subprocess.DEVNULL)
    else:
        path.chmod(0o600)


def private_write(path, text, owner=None):
    path = Path(path)
    if owner is None and path.exists() and os.name != "nt":
        owner = (path.stat().st_uid, path.stat().st_gid)
    fd, temporary = tempfile.mkstemp(prefix=".node-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            private_permissions(temporary)
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        if owner is not None and os.name != "nt":
            os.chown(temporary, *owner)
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def ssh_command(invite, directory, local_port, distributed=False):
    directory = Path(directory).resolve()
    return ["ssh", "-F", str(directory / "ssh_config"), "-NT",
            "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes", "-o", "IdentityAgent=none",
            "-o", "StrictHostKeyChecking=yes", "-o", "HostKeyAlgorithms=ssh-ed25519",
            "-o", "UpdateHostKeys=no", "-o", "ExitOnForwardFailure=yes",
            "-o", "ServerAliveInterval=20", "-o", "ServerAliveCountMax=3",
            "-o", f'UserKnownHostsFile="{(directory / "known_hosts").as_posix()}"',
            "-o", f'GlobalKnownHostsFile="{(directory / "ssh_config").as_posix()}"',
            "-i", str(directory / "id_ed25519"), "-p", str(invite["ssh_port"]),
            "-L", f"127.0.0.1:{local_port}:127.0.0.1:{GATEWAY_PORT}",
            "-R", f"127.0.0.1:{invite['remote_port']}:127.0.0.1:{DIST_PORT if distributed else 11434}",
            "-l", invite["ssh_user"], invite["ssh_host"]]
