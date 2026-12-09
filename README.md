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
| [Agent specifications](docs/AGENTS.md) | Behavior, tools and quality gates |
| [Roadmap](docs/ROADMAP.md) | Milestones, acceptance tests and team responsibilities |
| [Hardware inventory](configs/hardware.example.yaml) | Confirmed devices and measurements still needed |
| [Team meeting](docs/TEAM-MEETING.md) | Questions and decisions for the first meeting |
| [Contributing](CONTRIBUTING.md) | Branches, pull requests and engineering rules |

## Non-negotiable rules

The owner of each GPU has priority. Never silently lose a job. Never wake or sleep a device without its owner's policy. Never expose a user's files to another user. Never claim a result is verified without evidence. Keep the Pi lightweight. Code, documentation, UI labels and logs are English; assistant answers may follow the user's language.

## Try the old prototype

See [prototype instructions](prototype/README.md). Run only on an isolated trusted LAN or private VPN. It does not implement the planned accounts, durable scheduler, distributed worker protocol, power management, agents or mobile notifications. Do not treat its existing tests as validation of the new architecture.

## Repository

Proposed upstream: `VitalyRuso/SquadAI`. Private until the contributors decide otherwise. No project license selected yet; do not assume public redistribution rights for models, data or third-party workflows.
