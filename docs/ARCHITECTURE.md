# Architecture — draft 0.1

## Topology

```mermaid
flowchart TD
  U[Mobile / desktop PWA] -->|HTTPS| G[Pi gateway]
  G --> D[(SQLite + artifact store)]
  G --> Q[Durable queue / scheduler]
  G --> A[Agent runtime / tool registry]
  Q <-->|Authenticated outbound worker sessions| W1[RX 9070 XT]
  Q <-->|Authenticated outbound worker sessions| W2[RTX 5070 Ti]
  Q <-->|Authenticated outbound worker sessions| W3[RX 6950 XT]
  Q <-->|Authenticated outbound worker sessions| W4[GTX 1650 laptop]
  Q --> P[Power coordinator]
  P --> R[Authorized per-LAN WoL relays]
  A --> T[Isolated tools: math / legal / search / files]
  G <-->|Device-bound session| C[User desktop companion]
```

Gateway: FastAPI, SQLite WAL, static HTML/CSS/JS and SSE event streams. Use a single scheduler leader; persist state and avoid Redis/Kubernetes initially. Host database and artifact storage on reliable local storage with tested backups. A Pi failure stops coordination; do not promise high availability until recovery is tested. Heavy computation and untrusted code run outside the Pi. Private worker connectivity across homes via an authenticated overlay (candidate: Tailscale); only the user-facing HTTPS application is reachable by invited users. No public LLM, ComfyUI, SQLite or remote shell ports.

## Jobs and scheduling

Every job includes ID, user ID, chat ID, type, requested capabilities, budget, state, attempt, lease token, timestamps, idempotency key and checkpoint references. Acknowledge only after a durable transaction. Persist job events and use event IDs so reconnecting clients can resume. User-visible events are scoped to job ownership.

States: queued, waiting_for_capacity, waking_node, loading_model, running, verifying, paused, needs_approval, completed, failed, cancelled. Record reason codes separately: busy, gaming, unavailable, wake_denied, wake_timeout, missing_model, tool_failure. Retries are bounded with backoff; use leases, fencing tokens and atomic transitions to reject stale results. Delivery is at least once; avoid duplicate side effects with idempotent handlers or explicit reconciliation. Cancellation is cooperative; no guarantee of instant GPU interruption.

Workers advertise capabilities, models, VRAM available, slots, measured latency/throughput, health, temperature and owner policy. Select only compatible, authorized nodes; prefer warm models and shortest predicted finish time. Fair scheduling across users; bound outstanding jobs, output tokens, agent steps and concurrent tasks. Initially one GPU job per node, then benchmark parallel slots. Reserve memory for display/gaming. Do not aggregate VRAM across homes. Distinguish cluster saturation from user count; show actual counts, queue reason and ETA only when calibrated. No fake percentage progress. Chat should show saved/queued, cancellation and reconnection; notify on completion when supported and authorized.

## Power and gaming

Each owner sets opt-in schedules, wake permission, maximum duty time and idle sleep policy. Gaming overrides AI. Detect known game processes and per-process GPU activity; do not equate aggregate GPU utilization with gaming. Manual pause/stop overrides all scheduling. Drain or checkpoint active work according to the owner's policy; restart non-checkpointable generations if interrupted. Sleep only if explicitly enabled, no owner activity and no running jobs; never shut down a host automatically by default.

Across separate homes, Wake-on-LAN requires an always-reachable relay within each relevant broadcast domain (router feature or small always-on device). A VPN alone does not guarantee delivery of LAN broadcast packets. If both brothers share a LAN, one relay may serve both. A configured Android phone is a possible experimental local relay while it is online and on the target Wi-Fi, but background restrictions, roaming and loss of power make it unreliable as the only relay. Prefer the Pi/router at each site. Test wired Ethernet, BIOS/UEFI, NIC power settings, Windows sleep/hibernate/shutdown states independently. Wake from full shutdown is not guaranteed. Wake one compatible node, wait for authenticated heartbeat and model health, apply cooldown and bounded retries; otherwise preserve queue and report wake failure. Never wake opted-out devices.

## Client and privacy

PWA first for Android (including POCO X6 Pro), iOS and desktop; native wrapper only if justified. The phone is a control client, not required for inference. HTTPS, individual invite-only accounts, secure session cookies, CSRF defenses, per-user access checks, rate/size limits and encrypted backups. Worker credentials and desktop companion credentials are distinct and revocable. User content routed to friends' hardware may be visible to node administrators: be transparent, minimize transfers, offer trusted-node-only policy, avoid persistent worker copies. Do not promise end-to-end privacy from inference hosts. Device owner sees load metadata, not other users' content by default.

Local executor is separate from GPU worker. User explicitly pairs device and chooses workspace, validates canonical paths including symlinks/junctions, reviews patches and approves sensitive operations. Run tests in a restricted environment, no arbitrary remote shell, secrets excluded by default. Never give other users access to someone else's filesystem.

## Tool isolation

MCP registry exposes typed schemas and allowlisted tools, per-agent and per-user permissions, scoped credentials, timeouts and output validation. Treat retrieved content as untrusted; do not execute web instructions. File processing isolated with size, MIME, archive expansion and resource limits. Private Search routes only explicit user-selected requests to an isolated Tor-capable search service; no silent direct fallback, no access to local network or personal data, no bypass of access rights. Disable unsafe downloads and executable content by default. Tor is not an anonymity guarantee.

## Unresolved decisions

Pi model/RAM/storage, laptop RAM, friends' RAM/CPUs, actual network and relay capabilities, acceptable electricity budgets, model licenses and performance, user-facing HTTPS deployment, and notification delivery. Confirm before committing platform requirements.
