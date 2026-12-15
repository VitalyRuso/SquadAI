"""Ubuntu administrator: approve a node's public request and issue a private invite."""

import argparse
import json
import os
from pathlib import Path
import secrets
import socket

from node_config import GATEWAY_PORT, MODEL, PUBLIC_GATEWAY, load_json, private_write, public_key, validate_invite, validate_request


def approve(request, registry_path, authorized_keys, host_key, ssh_host, ssh_user, ssh_port, output):
    import fcntl
    registry_path, authorized_keys, output = map(Path, (registry_path, authorized_keys, output))
    validate_request(request)
    if request["version"] != 1:
        raise ValueError("SSH approval requires a public SSH enrollment request.")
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


def issue_remote(node_id, registry_path, output=None, *, owner=None):
    import fcntl
    invite = {"version": 2, "node_id": node_id, "model": MODEL, "gateway": PUBLIC_GATEWAY,
              "worker_token": secrets.token_urlsafe(32)}
    validate_invite(invite, {**invite, "name": node_id, "gpu_label": "unknown"})
    with registry_path.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        registry = load_json(registry_path)
        if node_id in registry or (output and output.exists()):
            raise ValueError("Node ID or output already exists. Choose a new one.")
        registry[node_id] = {"token": invite["worker_token"], "endpoint_url": f"pull://{node_id}"}
        if owner:
            if sum(entry.get("owner") == owner for entry in registry.values()) > 3 or len(registry) > 100:
                raise ValueError("Node limit reached. Retire an old device first.")
            registry[node_id]["owner"] = owner
        if output:
            private_write(output, json.dumps(invite, indent=2) + "\n",
                          owner=(output.parent.stat().st_uid, output.parent.stat().st_gid))
        try:
            private_write(registry_path, json.dumps(registry, indent=2) + "\n")
        except OSError:
            if output:
                output.unlink()
            raise
    return invite


def revoke_remote(node_id, registry_path):
    import fcntl
    with registry_path.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        registry = load_json(registry_path)
        if registry.get(node_id, {}).get("endpoint_url") != f"pull://{node_id}":
            raise ValueError("No matching HTTPS node. SSH credentials were not changed.")
        del registry[node_id]
        private_write(registry_path, json.dumps(registry, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description="Approve a SquadAI node on the Ubuntu coordinator")
    parser.add_argument("request", nargs="?", type=Path, help="Public request.json generated on the contributor's PC")
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--revoke-remote", metavar="NODE_ID", help="Disable one remote invitation")
    actions.add_argument("--remote", metavar="NODE_ID", help="Issue a private HTTPS invitation without SSH access")
    parser.add_argument("--ssh-host", help="Server IP/DNS reachable from that contributor's LAN or VPN")
    parser.add_argument("--ssh-user")
    parser.add_argument("--ssh-port", type=int, default=22)
    parser.add_argument("--registry", type=Path, default=Path(__file__).resolve().parent / "data/node_credentials.json")
    parser.add_argument("--host-key", type=Path, default=Path("/etc/ssh/ssh_host_ed25519_key.pub"))
    parser.add_argument("--output", type=Path, help="New private invitation JSON file")
    args = parser.parse_args()
    if os.name == "nt":
        parser.error("Approval runs on the Ubuntu coordinator; client setup supports Windows.")
    import pwd
    try:
        os.umask(0o077)
        if args.revoke_remote is not None:
            if args.request or args.ssh_user or args.ssh_host or args.output:
                parser.error("--revoke-remote only accepts a node ID and optional registry.")
            revoke_remote(args.revoke_remote, args.registry)
            print(f"Revoked HTTPS access for {args.revoke_remote}.")
            return
        if not args.output:
            parser.error("Provide --output for the private invitation.")
        if args.remote is not None:
            if args.request or args.ssh_user or args.ssh_host:
                parser.error("--remote cannot be combined with a request or SSH target.")
            issue_remote(args.remote, args.registry, args.output)
            print(f"Private HTTPS invitation for {args.remote} saved to {args.output}. Share only with its owner.")
            return
        if not (args.ssh_user and args.ssh_host and args.request):
            parser.error("Provide --remote NODE_ID or a request with --ssh-host and --ssh-user.")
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
