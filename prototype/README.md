# SquadAI v0.1.0

A LAN-first distributed AI chat gateway for a Raspberry Pi and Windows GPU PCs. The gateway stores chats and routes complete conversation histories to one available OpenAI-compatible inference server at a time. GPU workers advertise availability; they do not train models, combine VRAM, or run the inference server themselves.

## Requirements

- Raspberry Pi OS (preferably 64-bit), Python 3.11 or newer, persistent writable storage and network access to GPU PCs.
- Windows 10/11 GPU PCs with Python 3.11 or newer, GPU drivers, and an independently running OpenAI-compatible inference server (for example llama.cpp or LM Studio, using a supported GPU backend).
- A trusted private LAN or VPN with reserved/static IP addresses for the gateway and workers. A current browser. No Node.js, CDN, frontend build, Docker, Redis or external database is required.

## 1. Gateway installation (Raspberry Pi)

Extract this repository onto the Pi, open a terminal in its root, and run:

```bash
sudo apt update
sudo apt install -y python3 python3-venv
python3 --version
python3 -m venv .venv
.venv/bin/python -m pip install -r gateway/requirements.txt
cp .env.example .env
.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(32))'
.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(32))'
nano .env
chmod 600 .env
```

The commands print two separate random tokens. Set `AUTH_TOKEN` to the first and `CHAT_AUTH_TOKEN` to the second. Configure `ALLOWED_NODE_HOSTS` with the actual worker IP addresses (comma-separated, no ports). The sample IPs are illustrative and must be replaced with your network's addresses. `CHAT_AUTH_TOKEN` protects the UI's API; if left empty, all clients with network access have full chat access, including deletion. Do not leave it empty on a shared LAN.

Start the server from the repository root:

```bash
.venv/bin/python -m uvicorn gateway.main:app --host 0.0.0.0 --port 8000 --workers 1
```

Open `http://192.168.1.50:8000` in a browser, substituting the Pi's actual IP address. Enter the chat access token when prompted. Keep the gateway at **one Uvicorn worker process**. Chat and GPU reservations are in-process, while chat history and node registrations are persisted in SQLite.

## 2. Inference server on each Windows GPU PC

Install a compatible inference application and download a model appropriate for the GPU's VRAM. Configure its OpenAI-compatible server to listen on port 8080 and bind to the worker's LAN address or `0.0.0.0` instead of localhost only. A compatible backend is required: choose a supported Vulkan, ROCm/HIP or CUDA build as appropriate for the actual hardware and software. SquadAI is backend-independent and does not install GPU runtimes.

The inference server must implement `POST /v1/chat/completions` with non-streaming OpenAI-compatible responses and, unless `LLM_MODEL` is configured, `GET /v1/models`. Verify the latter from the PC and from the Pi:

```powershell
Invoke-RestMethod http://127.0.0.1:8080/v1/models
```

```bash
curl --fail http://192.168.1.101:8080/v1/models
```

If the server binds only to its LAN address, use that address in both checks. If it requires an API key, supply an `Authorization: Bearer ...` header when testing and configure `LLM_API_KEY` on the Pi. This MVP supports one shared upstream API key, if required. With `LLM_MODEL` empty, the first model advertised by each server is selected on each request. If all servers need a specific model ID, configure `LLM_MODEL` on the Pi. Use the same model on all nodes if consistent responses are important.

Restrict the Windows inference port to the Pi, for example in an elevated PowerShell session (replace the sample Pi IP):

```powershell
New-NetFirewallRule -DisplayName 'SquadAI inference from gateway' -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8080 -RemoteAddress 192.168.1.50 -Profile Private
```

Check for pre-existing broader inbound rules and remove or narrow them as appropriate; an additional allow rule does not override existing broad allow rules. Do not expose the inference server or gateway directly to the public internet.

## 3. Windows worker installation

Extract the same repository on each PC. Open PowerShell in its root:

```powershell
py -3 --version
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r node-worker\requirements.txt
Copy-Item .env.example .env
notepad .env
```

Set `AUTH_TOKEN` to the exact worker token configured on the gateway, not the chat token. Configure the following values for each PC:

```dotenv
GATEWAY_URL=http://192.168.1.50:8000
NODE_ID=gpu-01
NODE_NAME=RX 9070 XT
GPU_MODEL=RX 9070 XT
LOCAL_LLM_URL=http://127.0.0.1:8080
NODE_ENDPOINT_URL=http://192.168.1.101:8080
```

These are example network settings. Use a unique `NODE_ID` and reachable `NODE_ENDPOINT_URL` per PC. For example, assign `gpu-02` / `RTX 5070 Ti` to a second PC and `gpu-03` / `RX 6950 XT` to a third. The gateway uses `NODE_NAME` in message attribution. `GPU_MODEL` is used in cluster pills. Set `GPU_INDEX` if you want to monitor only one NVIDIA GPU. If `LOCAL_LLM_URL` is itself reachable from the Pi, `NODE_ENDPOINT_URL` can be empty. The worker advertises the reachable endpoint; the local URL is not proxied by the worker.

Start the worker:

```powershell
.\.venv\Scripts\python.exe node-worker\worker.py
```

Use these commands in the running worker's console:

| Command | Behavior |
| --- | --- |
| `auto` | Detect game processes and GPU utilization automatically. Default. |
| `in_game` | Stop accepting new inference requests; manual override. |
| `online` | Force availability, even if GPU utilization is high. |
| `status` | Print mode and last detected status. |
| `quit` | Stop the worker. The Pi marks it offline after 30 seconds. |

You can also start in a manual mode: `python node-worker/worker.py --mode in_game`. `--env` accepts a custom environment-file path. Environment variables already set by the OS take precedence over `.env` values. In auto mode, a known game process or GPU utilization above 35% marks the worker `in_game`. If NVIDIA metrics are unavailable, the worker tries Windows GPU performance counters, then falls back to executable-name detection. Extend `GAME_PROCESSES` with comma-separated executable names. If neither metrics nor process detection works, the worker withholds the GPU. Availability is sampled, not a hard real-time preemption mechanism.

## 4. Run continuously

For the Pi, create a systemd service. This example assumes the repository lives at `/opt/squadai`, the virtual environment is inside that directory, and a dedicated unprivileged user named `squadai` owns it. Create that user and adjust ownership/permissions before using this unit. Adapt the paths and user to your installation.

```ini
[Unit]
Description=SquadAI Gateway
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=squadai
Group=squadai
WorkingDirectory=/opt/squadai
ExecStart=/opt/squadai/.venv/bin/python -m uvicorn gateway.main:app --host 0.0.0.0 --port 8000 --workers 1
Restart=on-failure
RestartSec=5
NoNewPrivileges=true
UMask=0077

[Install]
WantedBy=multi-user.target
```

Save the unit as `/etc/systemd/system/squadai.service` and run:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now squadai
sudo journalctl -u squadai -f
```

On Windows, use Task Scheduler to run the virtual environment's `python.exe` with `node-worker\worker.py` as the argument and the repository root as the working directory. Trigger at user logon, enable restart on failure, and use the interactive console when manual control is needed. The inference server also needs its own startup configuration.

## API contract

All paths below start with `/api`. When configured, send the chat token in `Authorization: Bearer <token>` for every chat/status endpoint. Heartbeats require the separate worker token.

| Method | Path | Behavior |
| --- | --- | --- |
| POST | `/nodes/heartbeat` | Validate and upsert node status. |
| GET | `/nodes` | Return registered nodes, computed status and reservation flag. |
| GET | `/chats` | List chats in recent-activity order. |
| POST | `/chats` | Create an empty chat; returns HTTP 201. |
| DELETE | `/chats/{chat_id}` | Delete chat and its messages; returns HTTP 204. |
| GET | `/chats/{chat_id}/messages` | Return ordered message history. |
| POST | `/chats/{chat_id}/message` | Accept `{"content":"Hello"}`; persist user message, route inference, and return `user_message` and `assistant_message`. |
| POST | `/chats/{chat_id}/message` | Accept `{"retry":true}` to reuse the last unanswered user message. |

Errors use `{"detail":"English message"}`. HTTP 503 means no GPU is eligible (offline, gaming, or already reserved). HTTP 502 means the inference server failed; HTTP 504 means it timed out. HTTP 409 means a chat is busy, a new message is blocked by an unanswered message, or there is nothing to retry. HTTP 413 means the stored conversation exceeds the configurable character limit. Start a new chat for an oversized history. User messages are deliberately retained when inference fails. The UI offers a retry without creating duplicate user turns.

## Architecture and operational boundaries

- SQLite uses WAL, foreign keys, parameterized SQL and independent short transactions. Network operations do not hold SQLite transactions open.
- A single gateway process reserves one inference endpoint per request and distributes requests to least-recently-assigned eligible nodes. Different GPUs can serve different conversations concurrently. One message is handled by one GPU; this is not model sharding or distributed tensor parallelism.
- Heartbeats run every 10 seconds, status becomes offline after more than 30 seconds, and the UI polls every 5 seconds. `busy` is independent of the reported status. GPU utilization can classify the worker as In Game during its own inference. New scheduling stops when a node reports In Game, but an already-running request is not interrupted.
- Worker heartbeats indicate the worker process is reachable, not that its LLM server is healthy. An unavailable inference server produces a recoverable gateway error. After an HTTP timeout or gateway restart, a remote inference server may still be completing an old request; a hard cross-process lease or cancellation protocol is outside v0.1.
- Every message sends the complete stored conversation. `MAX_HISTORY_CHARS` is a gateway resource guard, not a tokenizer-aware context budget; choose a model with sufficient context, tune the guard, or start a fresh chat. `MAX_OUTPUT_TOKENS` limits requested generation length.
- Chat access uses a shared token, not per-user accounts. Browser tokens are stored in session storage. Network traffic is plain HTTP in the sample; use HTTPS through a trusted reverse proxy or a private encrypted VPN on untrusted networks. Only configure trusted worker IPs; the endpoint allowlist limits arbitrary-host requests, not access to arbitrary services on those trusted hosts. The upstream inference server may not support its own authentication; restrict it at the firewall. Limit request rates and sizes at a reverse proxy if broader access is required.
- There is no automatic upstream retry, token streaming, model installation, GPU preemption or multi-gateway replication. A retry is an explicit user action. Back up the database using SQLite's online backup facility or stop the gateway before copying database files; do not copy only the main file during active WAL writes.

## Tests

From the repository root with both requirements files installed:

```bash
python -m unittest discover -s tests -v
```

The automated tests use a mock OpenAI-compatible server and mocked GPU detection. They cover authentication, static serving, heartbeat expiry, chat persistence and deletion, full-history forwarding, concurrency, retries, and gaming detection policy. Actual Windows performance counters and the physical GPUs require on-device validation. Verify each worker manually in `auto`, `in_game`, and `online` modes and send a chat through each node before unattended deployment.

### Build verification

During this build, all 12 Python tests passed and `node --check web/app.js` passed. A live Chromium smoke test could not run because the test environment blocked local HTTP navigation. No physical Windows GPUs or Raspberry Pi were available for hardware validation. Node.js is used only for the optional JavaScript syntax check, not for deployment.
