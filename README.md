<div align="center">

# 🧠 SquadAI

**One assistant. A whole squad behind it.**

*A private, distributed AI workspace for a group of friends — pooling heterogeneous home GPUs and a 24/7 Raspberry Pi gateway into a unified, mobile-friendly assistant with specialized agents.*

![Status](https://img.shields.io/badge/Status-Pre--Alpha-orange?style=flat-square)
![Architecture](https://img.shields.io/badge/Architecture-Distributed_Hybrid_Cluster-blue?style=flat-square)
![Total VRAM](https://img.shields.io/badge/Cluster_VRAM-52_GB_(4_Nodes)-76b900?style=flat-square)
![Internals](https://img.shields.io/badge/Internals-English--First-lightgrey?style=flat-square)
![UI Languages](https://img.shields.io/badge/UI-EN_%7C_ES_%7C_RU-blueviolet?style=flat-square)

</div>

---

> [!NOTE]
> **Project Status: Foundation / Pre-Alpha.**  
> The specifications below define the target multi-user architecture. The initial single-room LAN chat MVP is preserved in [`prototype/`](./prototype) for isolated testing and must not be exposed to the public internet.

## ✨ Overview

**SquadAI** turns a group of personal computers across different homes into a shared, fault-tolerant AI platform. End users interact through a single mobile-friendly web app (PWA) and desktop companion—without managing models, prompts, MCP servers, or GPU availability.

* **Zero friction for users:** One unified chat with automatic task routing, adaptive reasoning depth (`Instant` → `Agent`), and automatic prompt construction.
* **Owner-first compute:** Gaming and workstation loads always take priority over background AI inference.
* **Durable execution:** Tasks survive node sleep, gaming sessions, and high load via persistent queue states and optional Wake-on-LAN relays.

---

## 🤖 Product & Specialized Agents

| Module | Capabilities & Tooling | Verification & Guarantees |
| :--- | :--- | :--- |
| **💬 General Assistant** | Streaming chat, persistent history, adaptive model selection (`FAST` / `SMART` / `DEEP`), and automatic prompt enhancement. | Context-compressed routing; responses adapt to the user's language. |
| **⚖️ Legal Pro** | Spanish legal case analysis (*casos prácticos*), statutory lookup, contract review, and structured legal opinions (*dictámenes*). | Grounded in **BOE**, **CENDOJ**, and **EUR-Lex** with mandatory citation verification. |
| **📐 Math Pro** | Symbolic and numerical solving, step-by-step tutoring, hints, solution checks, and photo formula recognition. | Verified via **SymPy**, **NumPy**, **SciPy**, **Z3**, and **Lean 4** with explicit verification scope. |
| **💻 Developer Studio** | Repository-aware coding, multi-file diffs, test execution, and local file actions via **SquadAI Desktop Companion**. | Sandboxed to user-approved workspaces; requires review before applying destructive changes. |
| **📄 Document & Vision** | Upload analysis, OCR/screenshot understanding, and generation of `.docx`, `.xlsx`, `.pptx`, and `.pdf` deliverables. | Isolated per-user file storage; zero cross-user file visibility. |
| **🎨 Image Studio** | Natural-language image generation, editing, inpainting, and upscaling routed to curated **ComfyUI** workflows. | Automated prompt engineering and workflow selection without exposing raw sampler settings. |
| **🔎 Deep & Private Research** | Multi-step source-backed web research plus an explicitly toggled **Private Search** mode routed through isolated **Tor MCP**. | Fail-closed Tor routing (never silently falls back to clearnet); no absolute anonymity guarantees. |
| **⏱️ Automations** | Natural-language scheduled tasks, study drills, reminders, and mobile push notifications. | Subject to per-user quotas, owner power policies, and explicit action permissions. |

---

## ⚡ Cluster Hardware & Compute Topology

The cluster distributes independent jobs across four heterogeneous GPU nodes connected over a private mesh network (**Tailscale**), coordinated by an always-on **Raspberry Pi** gateway.

| Node ID | Owner / Location | Hardware | VRAM / RAM | Primary Compute Role |
| :--- | :--- | :--- | :--- | :--- |
| **Gateway (24/7)** | Vitaly | Raspberry Pi | Always-On | Auth, API gateway, persistent job queue, scheduler, WoL coordinator |
| **Node 01** | Vitaly | Ryzen 7 7800X3D · **RX 9070 XT** | 16 GB VRAM · 32 GB DDR5 | Heavy reasoning (`DEEP`), Legal Pro, Math Pro, ComfyUI workflows |
| **Node 02** | Friend #1 | **RTX 5070 Ti** | 16 GB VRAM | High-speed CUDA inference, Developer Studio, parallel chat slots |
| **Node 03** | Friend #2 | **RX 6950 XT** | 16 GB VRAM | General chat (`SMART`), specialized agents, document processing |
| **Node 04** | Vitaly (Laptop) | Core i7 9th Gen · **GTX 1650** | 4 GB VRAM | Lightweight routing (`FAST`), classification, summarization, fallback |

> [!IMPORTANT]
> **52 GB Total Cluster VRAM** represents distributed capacity across independent nodes—models are scheduled onto compatible GPUs rather than sharded across WAN links.

---

## 🌍 English-First, Multilingual by Design

SquadAI strictly separates internal engineering language from user-facing localization:

* **Internals (`English-First`):** Source code, comments, GitHub issues/PRs, system prompts, MCP schemas, API status codes (e.g., `WAITING_FOR_GPU`), and logs are **100% English**.
* **User Interface (`3 Languages`):** Native localization support for **English (`en`)**, **Spanish (`es`)**, and **Russian (`ru`)** via `web/locales/`.
* **Assistant Responses (`Auto-Detect`):** Agents automatically respond in the language of the user's message while preserving original legal/technical source texts.

---

## 🛡️ Non-Negotiable Engineering Rules

1. **Owner Priority:** Each GPU owner has absolute priority. Detecting a game process or enabling **Gaming Mode** immediately blocks new assignments without killing active requests abruptly unless configured.
2. **Zero Silent Job Loss:** Every request is persisted with explicit lifecycle states (`QUEUED` → `WAITING_FOR_GPU` → `WAKING_NODE` → `LOADING_MODEL` → `RUNNING` → `VERIFYING` → `COMPLETED`).
3. **Consent-Based Power Management:** Never wake (WoL) or sleep a machine outside its owner's explicit power policy and schedule.
4. **Strict Data Isolation:** Personal chat history, uploaded files, memory, and local desktop workspaces are strictly isolated per user account.
5. **No Unverified Claims:** Legal citations and mathematical proofs must never be marked verified without programmatic or source-backed confirmation.
6. **Keep the Pi Lightweight:** All heavy inference, embeddings, and media generation run on GPU workers—never on the Raspberry Pi.

---

## 📂 Repository Structure & Start Here

```text
SquadAI/
├── .github/                  # Issue and Pull Request templates
├── configs/                  # Cluster hardware & policy configuration templates
├── docs/                     # Core architectural and product specifications
├── prototype/                # Legacy v0.1.0 LAN chat MVP (isolated testing only)
├── CONTRIBUTING.md           # Branching, PR rules, and engineering standards
└── README.md                 # Project overview
```

| Document | Purpose |
| :--- | :--- |
| [`docs/ARCHITECTURE.md`](./docs/ARCHITECTURE.md) | System components, durable queue, power/WoL policies, Tailscale networking, and security boundaries |
| [`docs/AGENTS.md`](./docs/AGENTS.md) | Agent specifications, MCP tool registries, reasoning tiers, and verification gates |
| [`docs/LOCALIZATION.md`](./docs/LOCALIZATION.md) | English-first rules, `en`/`es`/`ru` UI localization schema, and multilingual test criteria |
| [`docs/ROADMAP.md`](./docs/ROADMAP.md) | Version milestones (`v0.1` → `v1.0`), acceptance tests, and contributor responsibilities |
| [`docs/TEAM-MEETING.md`](./docs/TEAM-MEETING.md) | Hardware inventory checklist and architectural decisions for the founding team |
| [`configs/hardware.example.yaml`](./configs/hardware.example.yaml) | Node capability declarations, VRAM limits, and owner scheduling policies |
| [`CONTRIBUTING.md`](./CONTRIBUTING.md) | Git workflow, code review rules, and testing requirements |

---

## 🗺️ Roadmap

| Milestone | Scope |
| :--- | :--- |
| **v0.0.1** | Architecture foundation, hardware inventory, contracts, and engineering docs *(Current)* |
| **v0.1** | Multi-user accounts, persistent chat history, streaming responses, GPU queue, and `en`/`es`/`ru` PWA |
| **v0.2** | Capability-aware scheduler (`FAST` / `SMART` / `DEEP`), Gaming Mode policies, and Wake-on-LAN relays |
| **v0.3** | Agent Runtime, MCP tool registry, **Math Pro** (SymPy/Z3), and **Legal Pro** (Spanish law RAG + verifier) |
| **v0.4** | **Document Studio**, **Vision**, and **Image Studio** (ComfyUI workflow routing) |
| **v0.5** | **Developer Studio** & Windows **Desktop Companion** with diff review and sandboxed tests |
| **v0.6+** | Multi-agent orchestration, natural-language **Automations**, **Agent Studio**, and Eval Engine |

---

## 🧪 Trying the Legacy Prototype (`prototype/`)

> [!WARNING]
> Run `prototype/` **only** inside a trusted LAN or encrypted Tailscale VPN. It does not implement user accounts, durable queues, Wake-on-LAN, or multi-user isolation. Keep Uvicorn set to **1 worker process** because GPU reservations in the prototype are stored in memory.

```bash
# 1. Clone the repository
git clone [https://github.com/VitalyRuso/SquadAI.git](https://github.com/VitalyRuso/SquadAI.git)
cd SquadAI/prototype

# 2. Run automated verification suite
pip install -r gateway/requirements.txt -r node-worker/requirements.txt
python -m unittest discover -s tests -v
```

See [`prototype/README.md`](./prototype/README.md) for full Raspberry Pi `systemd` and Windows GPU worker setup instructions.

---

## 📜 Repository & Licensing

* **Upstream:** `VitalyRuso/SquadAI` (Private until contributors decide otherwise).
* **License:** No open-source license has been selected yet. Do not assume public redistribution rights for bundled configurations, models, datasets, or third-party ComfyUI workflows.
