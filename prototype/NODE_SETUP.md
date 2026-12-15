# Join as an inference node

Downloading a repository never runs code automatically. Start the guided setup
explicitly after cloning the branch containing this feature.

## Open the shared chat

Use the [shared web app](https://squadai-network.pages.dev/) directly if you
only want to chat. For the Windows launcher, get the right branch in one step.

```powershell
git clone --branch feature/local-ai-chat https://github.com/VitalyRuso/SquadAI.git
cd SquadAI
.\run
```

On Windows, run `.\run` in PowerShell, type `run` in Command Prompt or double-click
`run.cmd`. The original `squadai.cmd` works too. The launcher checks for a usable
Python 3.11+ and the Ollama CLI. If something is missing, press Enter to open
only the web chat, or **S** to install the missing components with WinGet for
your user account. It selects Python 3.13 when no compatible Python is found.
It rechecks both tools before continuing. Approve any prompts from Windows.
If WinGet is unavailable, update App Installer or use the official download links
shown in the terminal. Then run the launcher again.

On Linux and macOS use `./squadai` with Python 3.11+ and install Ollama separately
to share compute. Model downloads and node enrollment still require consent.
Use `git pull --ff-only` on this branch to update the code.

1. Enter your approved email and the eight-digit one-time sign-in code. Until
   the sender is configured, the administrator can issue a code from
   **Configurar acceso**. The personal token login remains available.
2. Optional compute sharing requires a trusted account approved for enrollment.
   Choose **Vincular PC** in the sidebar and paste the five-minute device code
   into the launcher. Never send this code to someone else. The PC may see
   assigned conversation histories. Each account can have up to three linked PCs.
3. Follow the guided Ollama setup and choose automatic sharing, battery policy
   and background startup if desired. Rerunning the launcher resumes a pending
   installation. You can close it after background startup.
4. Use **Compartir cómputo** to pause or resume assignment to each of your own
   PCs. The server remembers the switch even across restarts. It does not kill a
   running generation, stop Ollama, free memory immediately or override local
   game, offline or battery restrictions. The local-only launcher on port 8765
   has an independent switch for its own queue.

## From another home over HTTPS

Ask the coordinator administrator for **one private invitation per PC**. This
file is a reusable bearer credential. Anyone with a copy can act as that node,
receive assigned conversation histories and return answers until it is revoked.
Send it privately and keep it outside the repository. Do not paste it in chat,
a URL or a GitHub issue. Chat login is separate.

Install Git, Python 3.11+ and [Ollama](https://ollama.com/download). Keep Ollama
on 127.0.0.1. No VPN, OpenSSH, inbound port or router change is needed for this
mode. Clone the feature branch, or switch to it and pull if already cloned.

```bash
git clone --branch feature/local-ai-chat https://github.com/VitalyRuso/SquadAI.git
cd SquadAI
```

Save the invitation outside the checkout and substitute its real path below.
On Windows PowerShell run

```powershell
py -3 prototype/setup_node.py --invite "$HOME/Downloads/SquadAI-invite-example.json"
```

On Linux or macOS run

```bash
python3 prototype/setup_node.py --invite "$HOME/Downloads/SquadAI-invite-example.json"
```

The wizard checks Qwen3.5-9B, asks before downloading or running it, and shows
whether it used CPU or GPU. Choose a recognizable display name and hardware
label. Confirm the coordinator is https://squadai-network.pages.dev before
accepting. The wizard checks admission while paused, with no SSH keys or
forwarding. Choose `auto` to share when available or `in_game` to stay paused.
Select background operation and login startup if desired. See
[background controls](#background-controls) for status, pause and stop commands.
After setup, the saved private copy is in `prototype/data/node/invite.json`.
Use `--run` to reconnect interactively or `--background` with saved preferences.

While online the PC makes outbound HTTPS requests for assigned work. A job
includes the system prompt and the full history of the selected chat. Only
trusted contributors should run nodes. The client sends text to a fixed local
Ollama endpoint and returns the answer to the coordinator. It does not expose
Ollama, accept commands or give the node a chat login. One PC runs each turn.
Interrupted jobs are held in memory only. Use Retry after a failure.

### Administrator for remote nodes

Use one gateway process, authenticated chats, the default pilot model, an 8192
context, 1024 output tokens and the [private registry](#ubuntu-administrator-enable-scoped-admission-once).
The public route must forward `POST /api/nodes/poll` and `POST /api/nodes/result`
with Authorization intact and caching off. Keep the SSH heartbeat route private.
The pilot URL is pinned in `node_config.py`. Change it on both ends for a different deployment.

On Ubuntu use an existing private output directory owned by the intended
administrator and a fresh node ID. The output must be outside the repository.

```bash
sudo python3 /srv/apps/squadai/prototype/approve_node.py --remote example-pc \
  --output "$HOME/SquadAI-invite-example.json"
```

Transfer the file privately and remove unnecessary copies. To revoke the
credential without restarting or affecting SSH nodes run

```bash
sudo python3 /srv/apps/squadai/prototype/approve_node.py --revoke-remote example-pc
```

Revocation blocks subsequent job delivery and results. It cannot recall data
already delivered. A retired node may take 30 seconds to show as offline.
Use a fresh ID for a replacement device.

## Private LAN or VPN with SSH

### Contributor on Linux or macOS

```bash
git clone https://github.com/VitalyRuso/SquadAI.git
cd SquadAI
git switch feature/local-ai-chat
python3 prototype/setup_node.py
```

### Contributor on Windows PowerShell

```powershell
git clone https://github.com/VitalyRuso/SquadAI.git
cd SquadAI
git switch feature/local-ai-chat
py -3 prototype/setup_node.py
```

For this SSH setup, Python 3.11+, Ollama and the
OpenSSH client (`ssh` and `ssh-keygen`) are prerequisites. Setup checks them and
gives installation guidance if missing; it does not install system packages with
administrator rights. Get [Ollama from its official site](https://ollama.com/download).
On Windows, install the **client**, not an SSH server; see
[Microsoft's OpenSSH instructions](https://learn.microsoft.com/en-us/windows-server/administration/openssh/openssh_install_firstuse).

The wizard:

1. Detects Linux, Windows or macOS and checks prerequisites.
2. Offers to start Ollama on localhost for this session if it is stopped.
3. Asks before downloading the common Qwen3.5-9B model (several GB), sets an
   8192-token context and runs a short local response with consent.
4. Shows `ollama ps` so the contributor can see actual CPU/GPU/mixed execution.
5. Creates a dedicated Ed25519 key pair and asks for node and hardware labels.
6. Writes `prototype/data/node/request.json`, containing only public enrollment
   information. Send that file to the coordinator administrator.
7. Accepts the private invitation returned by that administrator, displays the
   target and asks for trust before opening any coordinator connection.
8. Creates/reuses `.venv`, installs missing worker dependencies with consent,
   pins the server host key, opens loopback-only SSH forwarding and checks node
   admission while paused. Then starts the existing worker in the chosen mode.

If approval takes time, press Enter at the invitation prompt and rerun later:

```bash
python3 prototype/setup_node.py --invite /path/to/invitation.json
```

On Windows use `py -3` instead of `python3`. Subsequent connections use:

```bash
python3 prototype/setup_node.py --run
```

After admission, the wizard asks whether to keep the node in the background,
which sharing mode to use, whether to pause on battery (recommended default), and
whether to start automatically at user login. The background choice uses systemd
user services on Linux, a LaunchAgent on macOS, or an interactive-user Scheduled
Task on Windows. It never requests an administrator password or enables system-wide
startup. Run the node as your normal user, without `sudo`. Linux background operation requires a working systemd user manager;
otherwise keep foreground mode. Keep this repository and its `.venv` at their installed paths.

If you choose foreground mode, keep the terminal open. Commands there are `status`,
`auto`, `online`, `in_game` and `quit`; Ctrl+C stops that session. An already-running
Ollama service is left running. SSH foreground sessions do not automatically reconnect.
The same node cannot run a foreground session and a background session together.

## Background controls

From the repository root (Windows: replace `python3` with `py -3`):

```bash
python3 prototype/setup_node.py --status
python3 prototype/setup_node.py --mode in_game    # pause sharing
python3 prototype/setup_node.py --mode auto       # resume automatic sharing
python3 prototype/setup_node.py --mode online     # manual availability; battery policy still applies
python3 prototype/setup_node.py --battery pause   # pause when unplugged
python3 prototype/setup_node.py --battery share   # explicitly allow battery use
python3 prototype/setup_node.py --stop
python3 prototype/setup_node.py --background     # start again with saved preferences
python3 prototype/setup_node.py --autostart enable
python3 prototype/setup_node.py --autostart disable
python3 prototype/setup_node.py --uninstall-service
```

A stopped background node can start again at the next login if autostart remains
enabled. Use `--autostart disable` or uninstall the service to prevent that.
Toggling autostart restarts an active node; it preserves a stopped node's state.
Uninstalling startup preserves node keys, invitations, models and conversations.

The background process reconnects after SSH or startup failures with a backoff of
2–60 seconds. HTTPS workers retry failed polls on their heartbeat cycle. It never downloads a model or installs dependencies unattended.
If it starts its own Ollama, it sets a two-minute model keep-alive to release idle
memory; a pre-existing Ollama service retains its own configuration. Loading a
released model adds latency to the first reply. It stops only its own children.
Sharing-mode and battery changes apply on the next control/heartbeat cycle, not
as cancellation of an existing generation. Models and gateway state can take up
to 30 seconds to expire after an unexpected disconnect.

`--status` shows the process, connection, last accepted availability, saved mode,
battery policy and login preference. Logs rotate at 1 MiB with two backups in
`prototype/data/node/service.log`; they do not contain prompts or credentials.
Private settings and status files stay under the ignored `data/node` directory.
OS startup definitions contain executable paths, not node tokens.

`--check` only checks prerequisites and lists installed local models. It does not
download, generate keys, connect to the coordinator or modify node configuration.

## Hardware and privacy

The Python setup and worker support all three systems; actual acceleration depends
on [Ollama hardware support](https://docs.ollama.com/gpu), drivers and available memory.
Apple Silicon can use Metal; Intel Macs use CPU only with current Ollama, which
requires macOS 14 or newer. Unsupported hardware may fall back to CPU. Do not
label a node GPU-accelerated unless the local check confirms it. Hardware labels
are owner-supplied descriptions, not attestations. No latency guarantee is inferred
from an OS or graphics card name.

Automatic sharing checks known game-process names on Linux, Windows and macOS.
Windows also checks NVIDIA utilization or Windows GPU counters. On macOS and
Linux without NVIDIA metrics, setup defaults to paused; explicitly select `auto`
to share when no known game is detected, or `online` for manual sharing.
Extend the worker's `GAME_PROCESSES` environment variable with exact process names
for other games. Steam and other launchers alone do not count as running games.
Unknown games can be missed; use `in_game` whenever you need to reserve your PC.
GPU counters may be unavailable, and sampling does not instantly interrupt a
generation or unload the model.

The node may process other members' prompts. Its owner can inspect that content.
The node invitation gives no access to anyone's chat API. Never share
`id_ed25519`, `invite.json` or a copy of the complete `data/node` directory.
Private files use 0600 on POSIX and a user-only ACL on Windows. The whole `data/`
directory is excluded from Git. Each invitation belongs to one PC. Only SSH mode needs a private key.

## Ubuntu administrator: enable scoped admission once

The gateway can retain legacy `AUTH_TOKEN` mode for local experiments. For shared
nodes, create a private registry and configure:

```dotenv
NODE_CREDENTIALS_FILE=data/node_credentials.json
ALLOWED_NODE_HOSTS=127.0.0.1
```

The registry is a JSON object; preserve existing nodes when migrating:

```json
{
  "existing-node-id": {
    "token": "existing private worker token of at least 32 characters",
    "endpoint_url": "http://127.0.0.1:11435"
  }
}
```

The file must be readable by the gateway service user and private (0600). Set
`AUTH_TOKEN` empty and restart the gateway once to enable the registry. When
`NODE_CREDENTIALS_FILE` is set, the shared token is never a fallback. Heartbeats
must match a registered node ID, its own credential and its exact endpoint.
Missing or malformed registries fail closed. Atomic registry updates are read
on each heartbeat; new approvals need no gateway restart.

## Ubuntu administrator: approve each SSH request

The administrator needs permission to update both the registry and the target SSH
user's `authorized_keys`. Example on the current deployment:

```bash
sudo python3 /srv/apps/squadai/prototype/approve_node.py /path/to/request.json \
  --ssh-host 192.168.1.10 --ssh-user manuel \
  --registry /srv/apps/squadai/prototype/data/node_credentials.json \
  --output /path/to/new-invitation.json
```

The script preserves existing SSH keys, assigns a free private port in 11435-11534,
generates a per-node credential and restricts the key to that forwarding port and
the coordinator's loopback API port. No shell, PTY or general-purpose forwarding
is granted. The Ed25519 server host key is read from `/etc/ssh/ssh_host_ed25519_key.pub`;
use `--host-key` if the server stores it elsewhere. Requests and hosts are validated;
invitations never contain an administrator password or a chat access token.

Return the generated private invitation to that contributor through a trusted
channel. `--ssh-host` must be reachable **from their PC**, typically a LAN or
private VPN address. For a PC without a private route use an [HTTPS invitation](#from-another-home-over-https).
Do not publish SSH or Ollama to the internet.

To revoke a node, remove its registry entry atomically and remove its dedicated
key line (identified by the node ID) from `authorized_keys`. Stop its active SSH
connection too if immediate disconnection is required: removing a key alone does
not terminate existing sessions. Heartbeat admission is revoked immediately;
previous node availability may remain visible for up to 30 seconds. Other nodes,
chat credentials, Jano and music do not need to be changed.

Windows/macOS code paths have automated checks but still need native-device trials.
