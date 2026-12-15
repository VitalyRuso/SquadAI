# Ubuntu pilot deployment

For new contributors, use the [cross-platform onboarding wizard](../NODE_SETUP.md).
Use an [HTTPS invitation](../NODE_SETUP.md#from-another-home-over-https) for PCs outside the LAN.
The SSH flow uses a separate public enrollment request.

This is a small trusted-user pilot, not the complete production architecture in
`docs/`. The gateway serves the existing real chat UI. The root `web/` stays a demo.

## Gateway

Place this repository at `/srv/apps/squadai`, create a dedicated `squadai` system
user, create a Python virtual environment there, install
`prototype/gateway/requirements.txt`, and create writable `prototype/data` owned
by that user. Install `squadai-gateway.service` under `/etc/systemd/system/`.
Use one gateway process. Keep a database backup before each upgrade.

Create private `prototype/.env` (0600, owned by squadai). Important settings:

```dotenv
AUTH_TOKEN=<random worker token>
CHAT_AUTH_TOKEN=
CHAT_USERS={"manuel":"<personal random token, at least 32 characters>"}
ALLOWED_NODE_HOSTS=127.0.0.1
ALLOWED_HTTP_HOSTS=127.0.0.1,localhost,squadai.your-domain.example
DATABASE_PATH=data/squadai.sqlite3
LLM_MODEL=squadai-qwen3.5:9b-8k
LLM_REASONING_EFFORT=none
CONTEXT_TOKENS=8192
MAX_OUTPUT_TOKENS=1024
MAX_HISTORY_CHARS=12000
INFERENCE_TIMEOUT_SECONDS=90
```

Personal tokens identify users and scope all chat reads, writes and deletion.
Use distinct tokens and stable owner names; removing a token revokes it on gateway
restart. Old prototype chats retain owner `local` and are not given to another user.
This pilot has no password registration, token-management UI or recovery workflow.
The operator can read the database. Trusted inference-host administrators can
inspect requests routed to their machines.

## Private connection to a GPU PC

For manual setup on an existing private network, use an SSH connection initiated by the PC. This keeps Ollama bound to loopback:

```bash
ssh -NT -o ExitOnForwardFailure=yes -o ServerAliveInterval=20 -o ServerAliveCountMax=3 \
  -L 127.0.0.1:18766:127.0.0.1:8766 \
  -R 127.0.0.1:11435:127.0.0.1:11434 \
  -i /path/to/dedicated-node-key user@ubuntu-server
```

Use a dedicated key restricted in the server's `authorized_keys` to these exact
forward destinations, with no shell or PTY. Do not copy administrative keys into
the repo. Run the existing worker with private environment settings:

```dotenv
GATEWAY_URL=http://127.0.0.1:18766
LOCAL_LLM_URL=http://127.0.0.1:11434
NODE_ENDPOINT_URL=http://127.0.0.1:11435
AUTH_TOKEN=<same worker token as gateway>
LLM_MODEL=squadai-qwen3.5:9b-8k
NODE_ID=manuel-pc
NODE_NAME=Manuel PC
GPU_MODEL=RTX 5070 (12 GB)
```

Supervise the SSH tunnel, Ollama and worker with user systemd services. Enable
user lingering if they should survive logout. Only the tunnel reconnects; failed
inference remains an explicit chat retry, never an automatic duplicate generation.
For additional PCs, use the [guided enrollment](../NODE_SETUP.md), which assigns
a distinct node ID and revocable credential. SSH mode requires a private route.
HTTPS enrollment requires the individual registry with AUTH_TOKEN empty.

## Web access

Validate locally first, including unauthenticated denial, cross-user access denial
and real inference. Then route an HTTPS hostname through Cloudflare Tunnel to
`http://127.0.0.1:8766`. Add an exact ingress rule before the existing catch-all;
preserve other routes and validate the configuration before restarting the tunnel.
Never expose Ollama or the worker heartbeat port separately. A subdomain under an
already-owned domain avoids a new domain purchase; it is not a new free domain.

The optional backup service and timer create a daily online SQLite backup at
04:15 Europe/Madrid. Create `prototype/data/backups` owned by squadai, install
both units and enable `squadai-backup.timer`. This retains a single latest snapshot
on the same disk; copy backups off-host and test restoration before relying on it.

Still pending before calling this full production: durable queue and restart/lease
recovery, off-host backups and restore drills,
resource quotas and measured interruption behavior. The web stays online on Ubuntu;
answers require an available GPU PC. Health polling can lag by up to 30 seconds.
