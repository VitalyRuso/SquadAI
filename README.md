# SquadAI

**One assistant. A whole squad behind it.**

A private, distributed AI workspace for a group of friends. Three gaming PCs and a laptop provide inference; an always-on Raspberry Pi coordinates jobs, accounts, power policies and agents. Users interact through a single mobile-friendly chat, without managing models or GPUs.

**Status: foundation / pre-alpha.** The previous LAN chat MVP is preserved in [`prototype/`](prototype/README.md) for experiments. It is not the final multi-user architecture and must not be exposed publicly. The specifications below describe proposed behavior, not implemented features.

## Product

- General chat with streaming, history and automatic model selection.
- Legal Pro: Spanish legal case analysis, dated official sources and citation verification.
- Math Pro: tool-backed solutions, tutoring, symbolic/numerical checks and explicit verification scope.
- Developer Studio: repository-aware coding, reviewed patches, isolated tests and a local companion on the user's own computer.
- Document Studio and Vision: analyze uploads, create downloadable documents, understand photographs and screenshots.
- Image Studio: route requests to curated ComfyUI workflows for generation and editing.
- Research: source-backed web search and optional explicitly selected Tor transport, without anonymity guarantees.
- Automations: durable scheduled jobs and notifications, subject to resource and permission limits.

## Start here

| Document | Purpose |
| --- | --- |
| [Architecture](docs/ARCHITECTURE.md) | Components, queue, power, network and security |
| [Localization](docs/LOCALIZATION.md) | English-first engineering and multilingual client requirements |
| [Agent specifications](docs/AGENTS.md) | Behavior, tools and quality gates |
| [Roadmap](docs/ROADMAP.md) | Milestones, acceptance tests and team responsibilities |
| [Hardware inventory](configs/hardware.example.yaml) | Confirmed devices and measurements still needed |
| [Team meeting](docs/TEAM-MEETING.md) | Questions and decisions for the first meeting |
| [Contributing](CONTRIBUTING.md) | Branches, pull requests and engineering rules |

## Non-negotiable rules

The owner of each GPU has priority. Never silently lose a job. Never wake or sleep a device without its owner's policy. Never expose a user's files to another user. Never claim a result is verified without evidence. Keep the Pi lightweight. English is the canonical engineering language for code, documentation, logs, API contracts, agent prompts and GitHub collaboration. The application supports English, Spanish and Russian interface translations from the first user-facing release. Assistant responses follow the selected response language or the detected message language. See [Localization](docs/LOCALIZATION.md).

## Try the old prototype

See [prototype instructions](prototype/README.md). Run only on an isolated trusted LAN or private VPN. It does not implement the planned accounts, durable scheduler, distributed worker protocol, power management, agents or mobile notifications. Do not treat its existing tests as validation of the new architecture.

## Repository

Proposed upstream: `VitalyRuso/SquadAI`. Private until the contributors decide otherwise. No project license selected yet; do not assume public redistribution rights for models, data or third-party workflows.

## Engineering preview

| Asset | Purpose |
| --- | --- |
| [Product brief](docs/PRODUCT.md) | Daily user journeys and pilot metrics |
| [Protocol](docs/PROTOCOL.md) | Proposed worker/job API and fencing contract |
| [Architecture decisions](docs/adr/) | Three proposed ADRs |
| [Backlog](docs/BACKLOG.md) | 17 prioritized issue candidates |
| [Benchmark plan](docs/BENCHMARKS.md) | Reproducible hardware and agent evaluation |
| [Security policy](SECURITY.md) | Trust model and release blockers |
| [Interactive demo](demo/README.md) | Local, trilingual UX concept with simulated capacity |
| [Changelog](CHANGELOG.md) | Foundation changes and status |

Run the concept demo locally:

```sh
python -m http.server 8765 --bind 127.0.0.1 --directory demo
```

Open http://127.0.0.1:8765. No GPU required. Run the independent scheduler simulation and foundation checks:

```sh
python tools/cluster_sim.py
python -m unittest discover -s tests -v
python tools/check_repo.py
```

GitHub Actions is configured to run foundation checks and the legacy prototype test suite on pushes and pull requests. The first remote run is not yet verified. Neither the demo nor the simulation is the production scheduler.

Optional: preview backlog issues with `python tools/seed_issues.py --repo VitalyRuso/SquadAI`. If GitHub CLI is installed and authenticated, add `--apply` to create missing issues. Review candidates before applying; existing exact-title matches are skipped. The script does not assign collaborators or create milestones.
