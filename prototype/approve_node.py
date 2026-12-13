"""Ubuntu administrator: approve a node's public request and issue a private invite."""

import argparse
import json
import os
from pathlib import Path
import secrets
import socket

from node_config import GATEWAY_PORT, MODEL, load_json, private_write, public_key, validate_invite, validate_request


def approve(request, registry_path, authorized_keys, host_key, ssh_host, ssh_user, ssh_port, output):
    import fcntl
    registry_path, authorized_keys, output = map(Path, (registry_path, authorized_keys, output))
    validate_request(request)
    if output.exists():
        raise ValueError("Invitation output already exists; choose a new path.")
    # Serialize approvals so concurrent administrators cannot allocate the same port.
    with registry_path.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        registry = load_json(registry_path) if registry_path.exists() else {}
        if request["node_id"] in registry:
            raise ValueError("Node already approved. Reuse its original invitation or revoke it before re-enrolling.")
        used = {value["endpoint_url"] for value in registry.values()}
        key = public_key(request["public_key"])
        old_keys = authorized_keys.read_text() if authorized_keys.exists() else ""
        if key.split()[1] in old_keys:
            raise ValueError("This public key already has server access. Use a new dedicated node key.")
        for port in range(11435, 11535):
            if f"http://127.0.0.1:{port}" in used:
                continue
            try:
                with socket.socket() as sock:
                    sock.bind(("127.0.0.1", port))
            except OSError:
                continue
            break
        else:
            raise ValueError("No free node forwarding port in 11435-11534.")
        invite = {"version": 1, "node_id": request["node_id"], "public_key": key, "model": MODEL,
                  "ssh_host": ssh_host, "ssh_user": ssh_user, "ssh_port": ssh_port, "remote_port": port,
                  "worker_token": secrets.token_urlsafe(32), "host_key": public_key(host_key)}
        validate_invite(invite, request)
        entry = (f'restrict,port-forwarding,permitopen="127.0.0.1:{GATEWAY_PORT}",'
                 f'permitlisten="127.0.0.1:{port}",command="/bin/false" {key} {request["node_id"]}\n')
        old_registry = dict(registry)
        registry[request["node_id"]] = {"token": invite["worker_token"], "endpoint_url": f"http://127.0.0.1:{port}"}
        keys_owner = (authorized_keys.parent.stat().st_uid, authorized_keys.parent.stat().st_gid)
        registry_owner = (registry_path.parent.stat().st_uid, registry_path.parent.stat().st_gid)
        output_owner = (output.parent.stat().st_uid, output.parent.stat().st_gid)
        try:
            private_write(authorized_keys, old_keys.rstrip() + "\n" + entry, owner=keys_owner)
            private_write(registry_path, json.dumps(registry, indent=2) + "\n", owner=registry_owner)
            private_write(output, json.dumps(invite, indent=2) + "\n", owner=output_owner)
        except OSError:
            private_write(authorized_keys, old_keys, owner=keys_owner)
            private_write(registry_path, json.dumps(old_registry, indent=2) + "\n", owner=registry_owner)
            raise
    return invite


def main():
    parser = argparse.ArgumentParser(description="Approve a SquadAI node on the Ubuntu coordinator")
    parser.add_argument("request", type=Path, help="Public request.json generated on the contributor's PC")
    parser.add_argument("--ssh-host", required=True, help="Server IP/DNS reachable from that contributor's LAN or VPN")
    parser.add_argument("--ssh-user", required=True)
    parser.add_argument("--ssh-port", type=int, default=22)
    parser.add_argument("--registry", type=Path, default=Path(__file__).resolve().parent / "data/node_credentials.json")
    parser.add_argument("--host-key", type=Path, default=Path("/etc/ssh/ssh_host_ed25519_key.pub"))
    parser.add_argument("--output", type=Path, required=True, help="New private invitation JSON file")
    args = parser.parse_args()
    if os.name == "nt":
        parser.error("Approval runs on the Ubuntu coordinator; client setup supports Windows.")
    import pwd
    try:
        os.umask(0o077)
        user = pwd.getpwnam(args.ssh_user)
        authorized_keys = Path(user.pw_dir) / ".ssh/authorized_keys"
        if not authorized_keys.parent.is_dir():
            raise ValueError("The SSH user's .ssh directory must already exist with correct ownership.")
        invite = approve(load_json(args.request), args.registry, authorized_keys, args.host_key.read_text(),
                         args.ssh_host, args.ssh_user, args.ssh_port, args.output)
        print(f"Approved {invite['node_id']} on private forwarding port {invite['remote_port']}.")
        print(f"Return only {args.output} to that contributor. It contains a node credential, not chat access.")
        print("The gateway must have NODE_CREDENTIALS_FILE pointing to this registry.")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"Approval stopped: {exc}\n")


if __name__ == "__main__":
    main()
