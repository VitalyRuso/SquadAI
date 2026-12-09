# Roadmap and acceptance gates

These are milestones, not delivery dates. Keep main deployable and merge only reviewed changes.

| Milestone | Scope | Gate |
| --- | --- | --- |
| M0 Foundation | Agree hardware, topology, ownership, repository access, threat model | Inventory and per-owner policies approved |
| M1 Compute | Authenticated outbound worker protocol, capability registry, persisted jobs and leases | Two remote nodes execute mock jobs; restart and duplicate delivery tests pass |
| M2 Chat | Individual accounts, private history, streaming, mobile PWA, queue feedback | 10 test accounts, 4 concurrent jobs, no cross-user data leaks, reconnect/cancel verified |
| M3 Power | Gaming detection, drain, WoL relay and owner settings | Each site tests permitted wake, game start, lost heartbeat and failed wake |
| M4 Agent runtime | Tool registry, routing, budgets, checkpointing | Tool permissions and hostile input tests pass |
| M5 Legal + Math | Source retrieval, verification and evaluation | Held-out benchmarks reviewed; verification labels accurate |
| M6 Vision + files + images | Uploads, document generation, ComfyUI workflow routing | Valid artifacts, memory contention and file isolation tests |
| M7 Developer Studio | Paired local executor, repo edits, tests, diff approval | Workspace escape and permission tests; no arbitrary shell |
| M8 Research + automation | Private search, schedules, notifications and task recovery | Fail-closed private transport, schedules and retry tests |
| M9 Pilot | 10 invited users, daily feedback, performance tuning | Measure availability, p95 queue/response time, user retention and cost; no known critical security bugs |

## Initial work allocation (proposed)

- Vitaly: core architecture, Pi deployment, orchestrator, AMD 9070 XT and existing model/workflow integration.
- RTX 5070 Ti contributor: NVIDIA worker, inference benchmarks and Windows startup.
- RX 6950 XT contributor: AMD worker, gaming detection, power and remote LAN testing.
- All: review APIs, privacy policies, real user tasks and acceptance tests. The brothers can share a wake relay if they are on the same LAN.

## First issues

1. Record confirmed hardware and network topology.
2. Define authenticated worker and job-event schemas.
3. Implement a transactional persistent queue and lease recovery.
4. Create mock worker and concurrent-user integration tests.
5. Benchmark one common text model on each GPU, including prefill, decode, VRAM and context limits.
6. Test remote relay and manual gaming priority on each site.
7. Design English mobile chat and queue states with Spanish/Russian response support.
8. Agree privacy boundary and developer companion permission model.
