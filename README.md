<div align="center">

# 🧠 SquadAI

> **Local AI trial:** see [prototype/README.md](prototype/README.md#local-ai-trial-this-branch)
> to run the real chat with Ollama. The root `web/` and `demo/` interfaces still use
> simulated responses. Multi-user production deployment remains pending.

> **Shared chat:** run `.\run` in PowerShell (or double-click `run.cmd`) on Windows or run `./squadai` on Linux/macOS.
> [Sign in and optionally link this PC](prototype/NODE_SETUP.md#open-the-shared-chat).
>
> **Contribute from another home:** use a [private HTTPS invitation](prototype/NODE_SETUP.md#from-another-home-over-https).
> For private SSH enrollment run `python3 prototype/setup_node.py` (Windows:
> `py -3 prototype/setup_node.py`). See [guided node setup](prototype/NODE_SETUP.md)
> for prerequisites and administrator approval. Cloning the repo never auto-enrolls a PC.

**One assistant. A whole squad behind it.**

*A private, distributed AI workspace for a group of friends — three gaming PCs and a laptop provide compute, while an always-on Raspberry Pi coordinates jobs, accounts, power policies, and specialized agents.*

![Status](https://img.shields.io/badge/Status-Foundation_%2F_Pre--Alpha-orange?style=flat-square)
![Cluster](https://img.shields.io/badge/Cluster_VRAM-52_GB_(4_GPU_Nodes)-76b900?style=flat-square)
![Frontend](https://img.shields.io/badge/Frontend-Modular_PWA_(EN_%7C_ES_%7C_RU)-6366f1?style=flat-square)
![Engineering](https://img.shields.io/badge/Engineering-English--First-lightgrey?style=flat-square)
![CI](https://img.shields.io/badge/CI-GitHub_Actions-2088FF?style=flat-square)

<br />

<img src="img/preview.png" alt="SquadAI Workspace Preview" width="100%" />

</div>

---

> [!NOTE]
> **Project Status: Foundation / Pre-Alpha.**  
> The modular mobile-first frontend is located in [`web/`](./web). Target multi-user backend specifications are defined in `docs/` and `contracts/`, while the initial single-room LAN MVP is preserved in [`prototype/`](./prototype) for isolated experiments.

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

---

## ⚡ Cluster Hardware & Compute Topology

Independent inference jobs are scheduled across four heterogeneous GPU nodes over a private encrypted mesh (**Tailscale**), coordinated by a 24/7 **Raspberry Pi** gateway.

| Node | Owner & Location | Hardware | VRAM / RAM | Role |
| :--- | :--- | :--- | :--- | :--- |
| **Gateway (24/7)** | Brothers' Home (Router) | Raspberry Pi (Ethernet) | Always-On | Auth, API gateway, durable job queue, scheduler, LAN WoL coordinator |
| **Node 01** | Vitaly (Home #1) | Ryzen 7 7800X3D · **RX 9070 XT** | 16 GB VRAM · 32 GB DDR5 | Heavy reasoning (`DEEP`), Qwen 3.6, Legal Pro, Math Pro, ComfyUI |
| **Node 02** | Brother #1 (Home #2) | **RTX 5070 Ti** | 16 GB VRAM | High-speed CUDA inference (`DEEP`/`SMART`), Code Studio, parallel slots |
| **Node 03** | Brother #2 (Home #2) | **RX 6950 XT** | 16 GB VRAM | Everyday chat (`SMART`), Legal Pro, document workloads |
| **Node 04** | Vitaly (Laptop) | Core i7 9th Gen · **GTX 1650** | 4 GB VRAM | Lightweight routing (`FAST`), classification, summarization, fallback |

> [!IMPORTANT]
> **52 GB Total Cluster VRAM** represents distributed capacity across independent machines—each inference job executes on a single compatible GPU rather than pooling VRAM across WAN links.

---

## 🛠️ Hardware Onboarding & Setup Guides (`docs/setup/`)

Step-by-step instructions for bringing the home cluster online:

| Guide | Target Machine | What It Covers |
| :--- | :--- | :--- |
| [`docs/setup/README.md`](./docs/setup/README.md) | **Cluster Overview** | Shared home router topology, Tailscale mesh (`100.x.y.z`), and setup order |
| [`docs/setup/raspberry-pi.md`](./docs/setup/raspberry-pi.md) | **Raspberry Pi (24/7)** | Tailscale, FastAPI Gateway (`systemd`, 1 worker), and Wake-on-LAN for both PCs |
| [`docs/setup/brother-1-rtx5070ti.md`](./docs/setup/brother-1-rtx5070ti.md) | **Brother #1 · RTX 5070 Ti** | `llama.cpp` CUDA server, Tailscale firewall, `node-worker` Gaming Mode, WoL |
| [`docs/setup/brother-2-rx6950xt.md`](./docs/setup/brother-2-rx6950xt.md) | **Brother #2 · RX 6950 XT** | `llama.cpp` Vulkan server (no ROCm needed), firewall, `node-worker`, WoL |

---

## 🛡️ Non-Negotiable Engineering Rules

1. **Owner Priority:** The owner of each GPU always has priority. Gaming detection or manual **Gaming Mode** immediately blocks new assignments.
2. **Zero Silent Job Loss:** Every job is persisted with explicit states (`QUEUED` → `WAITING_FOR_GPU` → `WAKING_NODE` → `LOADING_MODEL` → `RUNNING` → `VERIFYING` → `COMPLETED`).
3. **Consent-Based Power Control:** Never wake (Wake-on-LAN) or sleep a device outside its owner's explicit policy.
4. **Strict Data Isolation:** Never expose a user's chats, memory, uploaded files, or local workspaces to another user.
5. **Evidence-Backed Verification:** Never mark a legal citation or mathematical solution as verified without programmatic or source-backed proof.
6. **Keep the Pi Lightweight:** All heavy LLM inference, embeddings, and image workflows run on GPU nodes—never on the Raspberry Pi.
7. **English-First, Multilingual UI:** English is the canonical engineering language for code, documentation, logs, API contracts, agent prompts, and GitHub collaboration. The client UI supports **English (`en`)**, **Spanish (`es`)**, and **Russian (`ru`)** from the first user-facing release, while assistant responses follow the user's selected or detected message language.

---

## 📚 Architecture & Engineering Specs

| Document / Folder | Purpose |
| :--- | :--- |
| [`web/`](./web) | Modular trilingual (`EN` / `ES` / `RU`) mobile-first PWA frontend with AI PC Control & file uploads |
| [`docs/ARCHITECTURE.md`](./docs/ARCHITECTURE.md) | System components, durable queue, power/WoL policies, network topology, and security |
| [`docs/LOCALIZATION.md`](./docs/LOCALIZATION.md) | English-first engineering rules and multilingual client requirements |
| [`docs/AGENTS.md`](./docs/AGENTS.md) | Agent specifications, MCP tools, reasoning tiers, and verification quality gates |
| [`docs/ROADMAP.md`](./docs/ROADMAP.md) | Development milestones, acceptance tests, and team responsibilities |
| [`contracts/`](./contracts) | Proposed worker/job API contracts and fencing rules |
| [`configs/hardware.example.yaml`](./configs/hardware.example.yaml) | Confirmed hardware inventory, capabilities, and remaining measurements needed |
| [`SECURITY.md`](./SECURITY.md) | Trust model, isolation boundaries, and release blockers |
| [`CONTRIBUTING.md`](./CONTRIBUTING.md) | Branches, pull requests, commit standards, and engineering rules |

---

## 🚀 Quick Start: Run the Web App, Simulation & Checks

You can run the modular trilingual PWA frontend, scheduler simulation, and repository checks locally with **no GPU required**:

```bash
# 1. Launch the modular SquadAI PWA frontend (open [http://127.0.0.1:8765](http://127.0.0.1:8765))
python -m http.server 8765 --bind 127.0.0.1 --directory web

# 2. Run the independent cluster scheduler simulation
python tools/cluster_sim.py

# 3. Run automated foundation & prototype unit tests
python -m unittest discover -s tests -v

# 4. Run repository structure & contract consistency checks
python tools/check_repo.py
```

> [!TIP]
> **Connecting the Frontend to the Raspberry Pi Gateway:**  
> Edit [`web/js/config.js`](./web/js/config.js) and set `USE_MOCK_BACKEND: false` once your Raspberry Pi FastAPI endpoints (`/api/nodes` and `/api/chats/{id}/message`) are online.

---

## 🧪 Legacy Prototype (`prototype/`)

> [!WARNING]
> Run [`prototype/`](./prototype) **only** inside an isolated trusted LAN or encrypted Tailscale VPN. It does not implement user accounts, durable job scheduling, distributed worker fencing, agents, or mobile notifications. Keep Uvicorn configured with **1 worker process** (in-memory GPU reservations).

---

## 📜 Repository & Licensing

* **Upstream:** [`VitalyRuso/SquadAI`](https://github.com/VitalyRuso/SquadAI)
* **License:** No open-source license has been selected yet. Do not assume public redistribution rights for bundled models, datasets, configurations, or third-party ComfyUI workflows.
