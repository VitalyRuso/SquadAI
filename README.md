<div align="center">

# 🧠 SquadAI

**One assistant. A whole squad behind it.**

*A private, distributed AI workspace for a group of friends — three gaming PCs and a laptop provide compute, while an always-on Intel PC (no dedicated GPU) coordinates jobs, accounts, power policies, dynamic API providers, and specialized agents.*

![Status](https://img.shields.io/badge/Status-Foundation_%2F_Pre--Alpha-orange?style=flat-square)
![Cluster](https://img.shields.io/badge/Cluster_VRAM-48_GB_(4_GPU_Nodes)-76b900?style=flat-square)
![Providers](https://img.shields.io/badge/API_Admin-Encrypted_SQLite_%2B_Fallback-0ea5e9?style=flat-square)
![Frontend](https://img.shields.io/badge/Frontend-Modular_PWA_(EN_%7C_ES_%7C_RU)-6366f1?style=flat-square)
![Engineering](https://img.shields.io/badge/Engineering-English--First-lightgrey?style=flat-square)
![CI](https://img.shields.io/badge/CI-GitHub_Actions-2088FF?style=flat-square)

<br />

<img src="img/preview.png" alt="SquadAI Workspace Preview" width="100%" />

</div>

---

> [!NOTE]
> **Project Status: Foundation / Pre-Alpha.**  
> The modular mobile-first frontend is located in [`web/`](./web). External API providers and encrypted credentials are managed dynamically via `providers/` and `/admin` without server restarts. Target multi-user backend specifications are defined in `docs/` and `contracts/`, while the initial single-room LAN MVP is preserved in [`prototype/`](./prototype) for isolated experiments.

## ✨ Product Capabilities

Users interact through a single mobile-friendly PWA ([`web/`](./web)) and Windows Desktop Companion—without managing models, prompts, MCP servers, or GPU availability.

| Module | Capabilities & Tooling | Verification & Guarantees |
| :--- | :--- | :--- |
| **💬 General Chat** | Streaming responses, persistent history with pin/share/verify actions, and automatic routing (`FAST` / `SMART` / `DEEP`). | Context-compressed routing; answers automatically follow the user's language. |
| **⚖️ Legal Pro** | Spanish legal case analysis (*casos prácticos*), dated official sources, and statutory lookup. | Grounded in **BOE**, **CENDOJ**, and **EUR-Lex** with mandatory citation verification. |
| **📐 Math Pro** | Tool-backed solving, step-by-step tutoring, symbolic/numerical checks, and photo formula recognition. | Verified via **SymPy**, **NumPy**, **SciPy**, and **Z3** with explicit verification scope. |
| **💻 Code Studio** | Repository-aware coding, reviewed multi-file patches, isolated tests, and local companion execution. | Sandboxed to approved local workspaces; requires user review before applying changes. |
| **🤖 AI PC Control** | One-tap **Give AI Control** toggle with granular permissions (Screen/Mouse, Terminal, Workspace Files). | Explicit per-chat opt-in via Desktop Companion with instant one-click stop. |
| **📄 Document & Vision** | Upload photos, PDFs, Word/Excel files, or code archives via `+` menu and generate deliverables. | Strict per-user file isolation; zero cross-user file visibility. |
| **🎨 Image Studio** | Natural-language image generation and editing routed to curated **ComfyUI** workflows. | Automated prompt construction and workflow matching without exposing raw sampler parameters. |
| **🔎 Research** | Source-backed web search plus an explicitly selected **Private (Tor)** transport mode. | Fail-closed Tor routing (never falls back to clearnet silently); no anonymity guarantees. |
| **⏱️ Automations** | Durable scheduled background jobs, study drills, and mobile push notifications. | Governed by resource quotas, owner power policies, and explicit action permissions. |
| **🔌 API & Integrations Admin** | Dynamic provider management at `/admin` (enable/disable, priority, test connection, masked keys `sk-...a1b2`). | Encrypted `api_providers` in SQLite, 2-minute cache with instant invalidation, Paid Guard opt-in. |

---

## ⚡ Cluster Hardware & Compute Topology

Independent inference jobs are scheduled across four heterogeneous GPU nodes over a private encrypted mesh (**Tailscale**), coordinated by a 24/7 **Intel gateway PC without a dedicated GPU**.

| Node | Owner & Location | Hardware | VRAM / RAM | Role |
| :--- | :--- | :--- | :--- | :--- |
| **Gateway (24/7)** | Brothers' Home (Router) | Intel PC (iGPU / CPU-only, Ethernet) | Always-On · No dGPU | Auth, FastAPI gateway, durable job queue, scheduler, LAN WoL coordinator |
| **Node 01** | Vitaly (Home #1) | Ryzen 7 7800X3D · **RX 9070 XT** | 16 GB VRAM · 32 GB DDR5 | Heavy reasoning (`DEEP`), Qwen 3.6, Legal Pro, Math Pro, ComfyUI |
| **Node 02** | Brother #1 (Home #2) | **RTX 5070** | 12 GB VRAM | High-speed CUDA inference (`DEEP`/`SMART`), Code Studio, parallel slots |
| **Node 03** | Brother #2 (Home #2) | **RX 6950 XT** | 16 GB VRAM | Everyday chat (`SMART`), Legal Pro, document workloads |
| **Node 04** | Vitaly (Laptop) | Core i7 9th Gen · **GTX 1650** | 4 GB VRAM | Lightweight routing (`FAST`), classification, summarization, fallback |

> [!IMPORTANT]
> **48 GB Total Cluster VRAM** represents distributed capacity across independent machines—each inference job executes on a single compatible GPU rather than pooling VRAM across WAN links. The Intel gateway runs control-plane traffic only; no heavy LLM inference is executed on it.

---

## 🛠️ Hardware Onboarding & Setup Guides (`docs/setup/`)

Step-by-step instructions for bringing the home cluster online:

| Guide | Target Machine | What It Covers |
| :--- | :--- | :--- |
| [`docs/setup/README.md`](./docs/setup/README.md) | **Cluster Overview** | Shared home router topology, Tailscale mesh (`100.x.y.z`), and setup order |
| [`docs/setup/intel-gateway.md`](./docs/setup/intel-gateway.md) | **Intel PC Gateway (24/7)** | Tailscale, FastAPI Gateway (`systemd` / service, 1 worker), SQLite + `providers/`, Wake-on-LAN |
| [`docs/setup/brother-1-rtx5070.md`](./docs/setup/brother-1-rtx5070.md) | **Brother #1 · RTX 5070** | `llama.cpp` CUDA server, Tailscale firewall, `node-worker` Gaming Mode, WoL |
| [`docs/setup/brother-2-rx6950xt.md`](./docs/setup/brother-2-rx6950xt.md) | **Brother #2 · RX 6950 XT** | `llama.cpp` Vulkan server (no ROCm needed), firewall, `node-worker`, WoL |

---

## 🔌 Dynamic API Providers & Recent Fixes

- **Storage & Security (`providers/`):** `api_providers` table in SQLite with encrypted API keys and `extra_headers`. Keys are never returned to the frontend (masked as `sk-...a1b2`).
- **Service Layer (`squadai_free_hub.py`):** Loads active providers by priority with a **2-minute cache** (invalidated on admin changes) and automatic fallback on `429`, `5xx`, or timeouts.
- **Admin UI (`/admin`):** Provider table with toggle, status, priority, CRUD actions, and **Test Connection**.
- **Tests:** `tests/test_api_providers.py` — **16 unit tests + built-in selftest passing**; test servers stopped.
- **Bug Fixes:**
  - Fixed FastAPI `422` errors on `/v1/chat/completions` and chat message submission caused by `request` being parsed as a query parameter.
  - Fixed a broken page script caused by unescaped quotes in the English admin banner.

### One-Time Setup

From `SquadAI-main/SquadAI-main`:

```bash
# 1. Install dependencies
python -m pip install -r requirements.txt

# 2. Generate master encryption key and admin token
python -c "import base64,secrets; print('ENCRYPTION_KEY='+base64.urlsafe_b64encode(secrets.token_bytes(32)).decode()); print('ADMIN_TOKEN='+secrets.token_urlsafe(32))"

# 3. Add both values to .env in the same folder, then start the hub
python squadai_free_hub.py serve
```

Admin panel: http://127.0.0.1:8090/admin (sign in with ADMIN_TOKEN).
Back up ENCRYPTION_KEY: Losing it makes stored keys unrecoverable without re-entering them.

Operational Behavior & Known Limitations
.env Fallback: Active only while api_providers is empty. Once the first API is added in /admin, legacy .env keys are ignored—add all required providers before saving.

Paid Guard: Paid models (GPT, Claude, etc.) stay blocked unless Allow paid requests is explicitly enabled on that provider.

GPU Priority: Local GPU nodes still take precedence over cloud APIs.

Host Binding: Changing a provider's base URL requires re-entering the API key to prevent silent exfiltration to a new host.

Demo Tabs: Secondary admin tabs—including API Keys & .env—remain demo/non-persistent (flagged in the banner).

Not Migrated to /admin: BOE law checks, OpenRouter model listings (no keys required), and prototype/gateway (local GPU only).

Live Provider Verification: Browser checks used a local stub; real OpenAI, Anthropic, and third-party APIs have not yet been validated end-to-end.

🛡️ Non-Negotiable Engineering Rules
1. Owner Priority: The owner of each GPU always has priority. Gaming detection or manual Gaming Mode immediately blocks new assignments.
2. Zero Silent Job Loss: Every job is persisted with explicit states (QUEUED → WAITING_FOR_GPU → WAKING_NODE → LOADING_MODEL → RUNNING → VERIFYING → COMPLETED).
3. Consent-Based Power Control: Never wake (Wake-on-LAN) or sleep a device outside its owner's explicit policy.
4. Strict Data Isolation: Never expose a user's chats, memory, uploaded files, or local workspaces to another user.
5. Evidence-Backed Verification: Never mark a legal citation or mathematical solution as verified without programmatic or source-backed proof.
6. Keep the Gateway Lightweight: All heavy LLM inference, embeddings, and image workflows run on GPU nodes—never on the Intel gateway PC.
7. English-First, Multilingual UI: English is the canonical engineering language for code, documentation, logs, API contracts, agent prompts, and GitHub collaboration. The client UI supports English (en), Spanish (es), and Russian (ru) from the first user-facing release, while assistant responses follow the user's selected or detected message language.

Document / Folder	Purpose					
web/	Modular trilingual (EN / ES / RU) mobile-first PWA frontend with AI PC Control & file uploads					
providers/	Encrypted SQLite provider store, cache invalidation, masking, and connection tester					
docs/ARCHITECTURE.md	System components, durable queue, power/WoL policies, network topology, and security					
docs/LOCALIZATION.md	English-first engineering rules and multilingual client requirements					
docs/AGENTS.md	Agent specifications, MCP tools, reasoning tiers, and verification quality gates					
docs/ROADMAP.md	Development milestones, acceptance tests, and team responsibilities					
contracts/	Proposed worker/job API contracts and fencing rules					
configs/hardware.example.yaml	Confirmed hardware inventory, capabilities, and remaining measurements needed					
SECURITY.md	Trust model, isolation boundaries, and release blockers					
CONTRIBUTING.md	Branches, pull requests, commit standards, and engineering rules					

🚀 Quick Start: Run the Web App, Simulation & Checks
You can run the modular trilingual PWA frontend, scheduler simulation, and repository checks locally with no GPU required:

Bash# 1. Launch the modular SquadAI PWA frontend (open [http://127.0.0.1:8765](http://127.0.0.1:8765))
python -m http.server 8765 --bind 127.0.0.1 --directory web

# 2. Run the independent cluster scheduler simulation
python tools/cluster_sim.py

# 3. Run automated foundation, provider & prototype unit tests
python -m unittest discover -s tests -v

# 4. Run repository structure & contract consistency checks
python tools/check_repo.py

[!TIP]Connecting the Frontend to the Intel Gateway:Edit web/js/config.js and set USE_MOCK_BACKEND: false once your Intel PC FastAPI endpoints (/api/nodes and /api/chats/{id}/message) are online.

🧪 Legacy Prototype (prototype/)[!WARNING]Run prototype/ only inside an isolated trusted LAN or encrypted Tailscale VPN. It does not implement user accounts, durable job scheduling, distributed worker fencing, agents, or mobile notifications. Keep Uvicorn configured with 1 worker process (in-memory GPU reservations).

📜 Repository & Licensing

Upstream: VitalyRuso/SquadAI

License: No open-source license has been selected yet. Do not assume public redistribution rights for bundled models, datasets, configurations, or third-party ComfyUI workflows.

---

## ✅ Release Checklist (`RELEASE_CHECKLIST.md`)

### 1. Secrets, Encryption & Migration Safety
- [ ] Store `ENCRYPTION_KEY` and `ADMIN_TOKEN` in a secret manager / protected environment (not only an unbacked local `.env`) and archive an offline backup.
- [ ] Document and test an `ENCRYPTION_KEY` rotation runbook before onboarding additional users.
- [ ] Confirm `ENCRYPTION_KEY`, `ADMIN_TOKEN`, SQLite DB files, and raw keys are excluded from Git, logs, crash dumps, and CI artifacts.
- [ ] Verify the **`.env` → `api_providers` cutover** in a runbook: once the first provider is saved, legacy `.env` keys are no longer read.

### 2. Live Provider & Routing Verification
- [ ] Run a real smoke test for each enabled provider (e.g., OpenAI, Anthropic, OpenAI-compatible) verifying auth headers, streaming, error payloads, and `Retry-After` handling.
- [ ] Verify **Paid Guard** blocks paid models by default and allows them only when explicitly checked per provider.
- [ ] Test automatic fallback (`429`, `5xx`, timeout) across priority tiers without dropping the user response.
- [ ] Test simultaneous provider edit/disable in `/admin` to confirm the 2-minute cache invalidates immediately.
- [ ] Verify base-URL changes force key re-entry and do not leak credentials across hosts, ports, Docker networks, or proxies.

### 3. API Contract, Admin UX & Hardware Topology
- [ ] Re-verify `/v1/chat/completions` and chat message endpoints return `200`/expected streaming payloads (no `422` regressions).
- [ ] Visually mark legacy/demo admin tabs (especially **API Keys & .env**) as **Read-Only / Legacy** so operators cannot mistake them for live config.
- [ ] Confirm key masking (`sk-...a1b2`) across all admin list/detail responses and browser network payloads.
- [ ] Confirm cluster configs reflect **RTX 5070 (12 GB)** on Node 02 (48 GB total cluster VRAM) and the **Intel gateway PC (no dGPU)** handling control plane only.

### 4. Automated Gates & Rollback
- [ ] Pass `python -m unittest discover -s tests -v` (including `tests/test_api_providers.py`) and built-in selftest.
- [ ] Pass `python tools/check_repo.py` and `python tools/cluster_sim.py`.
- [ ] Confirm rollback plan (last known-good `squadai_free_hub.py` build, SQLite snaps
