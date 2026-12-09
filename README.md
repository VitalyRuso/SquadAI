<div align="center">

# 🧠 SquadAI

**One assistant. A whole squad behind it.**

*A private, distributed AI workspace for a group of friends — three gaming PCs and a laptop provide compute, while an always-on Raspberry Pi coordinates jobs, accounts, power policies, and specialized agents.*

![Status](https://img.shields.io/badge/Status-Foundation_%2F_Pre--Alpha-orange?style=flat-square)
![Cluster](https://img.shields.io/badge/Cluster_VRAM-52_GB_(4_GPU_Nodes)-76b900?style=flat-square)
![Engineering](https://img.shields.io/badge/Engineering-English--First-lightgrey?style=flat-square)
![UI Locales](https://img.shields.io/badge/UI-EN_%7C_ES_%7C_RU-blueviolet?style=flat-square)
![CI](https://img.shields.io/badge/CI-GitHub_Actions-2088FF?style=flat-square)

</div>

---

> [!NOTE]
> **Project Status: Foundation / Pre-Alpha.**  
> The specifications in `docs/` and `contracts/` define the target multi-user architecture, not yet the full production runtime. The initial single-room LAN chat MVP is preserved in [`prototype/`](./prototype) for isolated experiments and must not be exposed publicly.

## ✨ Product Capabilities

Users interact through a single mobile-friendly chat (PWA) and desktop companion—without managing models, prompts, MCP servers, or GPU availability.

| Module | Capabilities & Tooling | Verification & Guarantees |
| :--- | :--- | :--- |
| **💬 General Chat** | Streaming responses, persistent history, and automatic model selection (`FAST` / `SMART` / `DEEP`). | Context-compressed routing; answers automatically follow the user's language. |
| **⚖️ Legal Pro** | Spanish legal case analysis (*casos prácticos*), dated official sources, and statutory lookup. | Grounded in **BOE**, **CENDOJ**, and **EUR-Lex** with mandatory citation verification. |
| **📐 Math Pro** | Tool-backed solving, step-by-step tutoring, symbolic/numerical checks, and photo formula recognition. | Verified via **SymPy**, **NumPy**, **SciPy**, and **Z3** with explicit verification scope. |
| **💻 Developer Studio** | Repository-aware coding, reviewed multi-file patches, isolated tests, and local companion execution. | Sandboxed to approved local workspaces; requires user review before applying changes. |
| **📄 Document & Vision** | Upload analysis, photograph/screenshot understanding, and generation of downloadable `.docx`, `.xlsx`, `.pptx`, and `.pdf` files. | Strict per-user file isolation; zero cross-user file visibility. |
| **🎨 Image Studio** | Natural-language image generation and editing routed to curated **ComfyUI** workflows. | Automated prompt construction and workflow matching without exposing raw sampler parameters. |
| **🔎 Research** | Source-backed web search plus an explicitly selected **Private Search** mode over isolated **Tor** transport. | Fail-closed Tor routing (never falls back to clearnet silently); no anonymity guarantees. |
| **⏱️ Automations** | Durable scheduled background jobs, study drills, and mobile notifications. | Governed by resource quotas, owner power policies, and explicit action permissions. |

---

## ⚡ Cluster Hardware & Compute Topology

Independent inference jobs are scheduled across four heterogeneous GPU nodes over a private encrypted mesh (**Tailscale**), coordinated by a 24/7 **Raspberry Pi** gateway.

| Node | Owner | Hardware | VRAM / RAM | Role |
| :--- | :--- | :--- | :--- | :--- |
| **Gateway (24/7)** | Friend #1 and #2 | Raspberry Pi | Always-On | Auth, API gateway, durable job queue, scheduler, WoL coordinator |
| **Node 01** | Vitaly | Ryzen 7 7800X3D · **RX 9070 XT** | 16 GB VRAM · 32 GB DDR5 | Heavy reasoning (`DEEP`), Legal Pro, Math Pro, ComfyUI workflows |
| **Node 02** | Friend #1 | **RTX 5070 Ti** | 16 GB VRAM | High-speed CUDA inference, Developer Studio, parallel chat slots |
| **Node 03** | Friend #2 | **RX 6950 XT** | 16 GB VRAM | Everyday chat (`SMART`), specialized agents, document workloads |
| **Node 04** | Vitaly (Laptop) | Core i7 9th Gen · **GTX 1650** | 4 GB VRAM | Lightweight routing (`FAST`), classification, summarization, fallback |

> [!IMPORTANT]
> **52 GB Total Cluster VRAM** represents distributed capacity across independent machines—each inference job executes on a single compatible GPU rather than pooling VRAM across WAN links.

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

## 📚 Start Here — Architecture & Engineering Preview

### Core Specifications
| Document | Purpose |
| :--- | :--- |
| [`docs/ARCHITECTURE.md`](./docs/ARCHITECTURE.md) | System components, durable queue, power/WoL policies, network topology, and security |
| [`docs/LOCALIZATION.md`](./docs/LOCALIZATION.md) | English-first engineering rules and trilingual (`en` / `es` / `ru`) client requirements |
| [`docs/AGENTS.md`](./docs/AGENTS.md) | Agent specifications, MCP tools, reasoning tiers, and verification quality gates |
| [`docs/ROADMAP.md`](./docs/ROADMAP.md) | Development milestones, acceptance tests, and team responsibilities |
| [`configs/hardware.example.yaml`](./configs/hardware.example.yaml) | Confirmed hardware inventory, capabilities, and remaining measurements needed |
| [`docs/TEAM-MEETING.md`](./docs/TEAM-MEETING.md) | Agenda, hardware checklist, and architectural decisions for the founding team |
| [`CONTRIBUTING.md`](./CONTRIBUTING.md) | Branches, pull requests, commit standards, and engineering rules |

### Engineering Preview Assets
| Asset | Path | Purpose |
| :--- | :--- | :--- |
| **Product Brief** | `docs/` | Daily user journeys and 10–15 user pilot metrics |
| **Worker & Fencing Protocol** | [`contracts/`](./contracts) | Proposed worker/job API contracts and fencing rules |
| **Architecture Decisions** | `docs/` | Three proposed Architecture Decision Records (ADRs) |
| **Engineering Backlog** | [`tools/seed_issues.py`](./tools/seed_issues.py) | 17 prioritized issue candidates for GitHub Issues |
| **Benchmark Plan** | `docs/` | Reproducible hardware throughput and agent accuracy evaluation |
| **Security Policy** | [`SECURITY.md`](./SECURITY.md) | Trust model, isolation boundaries, and release blockers |
| **Interactive Concept Demo** | [`demo/`](./demo) | Local trilingual (`EN` / `ES` / `RU`) UX concept with simulated cluster capacity |
| **Changelog** | [`CHANGELOG.md`](./CHANGELOG.md) | Foundation milestones, changes, and verification status |

---

## 🚀 Quick Start: Concept Demo, Simulation & Checks

You can run the trilingual UI concept demo, scheduler simulation, and repository validation checks locally with **no GPU required**:

```bash
# 1. Launch the local trilingual UX concept demo (open [http://127.0.0.1:8765](http://127.0.0.1:8765))
python -m http.server 8765 --bind 127.0.0.1 --directory demo

# 2. Run the independent cluster scheduler simulation
python tools/cluster_sim.py

# 3. Run automated foundation & prototype unit tests
python -m unittest discover -s tests -v

# 4. Run repository structure & contract consistency checks
python tools/check_repo.py
```

> [!TIP]
> **Seeding the GitHub Backlog (Optional):**  
> Preview the 17 prioritized engineering issues before creating them:
> ```bash
> python tools/seed_issues.py --repo VitalyRuso/SquadAI
> # Add --apply (with authenticated GitHub CLI) to create missing issues
> ```

*Note: GitHub Actions CI is configured to run foundation checks and the legacy prototype test suite automatically on every push and pull request. Neither `demo/` nor `tools/cluster_sim.py` represents the final production scheduler.*

---

## 🧪 Legacy Prototype (`prototype/`)

> [!WARNING]
> Run [`prototype/`](./prototype) **only** inside an isolated trusted LAN or encrypted Tailscale VPN. It does not implement user accounts, durable job scheduling, distributed worker fencing, Wake-on-LAN, agents, or mobile notifications. Keep Uvicorn configured with **1 worker process** (in-memory GPU reservations).

See [`prototype/README.md`](./prototype/README.md) for Raspberry Pi `systemd` and Windows GPU worker setup instructions.

---

## 📜 Repository & Licensing

* **Upstream:** [`VitalyRuso/SquadAI`](https://github.com/VitalyRuso/SquadAI) (contributors should confirm whether to keep the repository public or switch to private during foundation development).
* **License:** No open-source license has been selected yet. Do not assume public redistribution rights for bundled models, datasets, configurations, or third-party ComfyUI workflows.
