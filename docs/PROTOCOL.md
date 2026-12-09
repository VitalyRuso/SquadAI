# Worker and job protocol — proposal v0.1

All paths below are proposed contracts for the new core, not endpoints exposed by the legacy prototype.

| Method and path | Principal | Purpose |
| --- | --- | --- |
| POST /api/v1/jobs | User | Submit idempotent job; return 202 after durable commit |
| GET /api/v1/jobs/{id} | Owner | Current state and reason |
| GET /api/v1/jobs/{id}/events | Owner | SSE with persistent event sequence and reconnect cursor |
| POST /api/v1/jobs/{id}/cancel | Owner | Cooperative cancellation |
| POST /api/v1/workers/heartbeat | Worker | Capabilities, availability, free slots and owner policy |
| POST /api/v1/workers/claim | Worker | Atomically claim compatible job and receive lease |
| POST /api/v1/workers/renew | Worker | Renew active lease |
| POST /api/v1/workers/result | Worker | Commit result using current fencing token |

Worker registration uses an administrator-approved device identity and revocable credentials. Worker requests originate outbound. No public remote shell. Job ownership is derived from the authenticated session; never trust a client-supplied user ID. Lease renewal and result commit must match worker identity, job ID and lease token. Use transactional compare-and-set. Replayed submission keys return the original job for the same owner and request digest; mismatched payload returns conflict. Lost leases requeue only retry-safe work; external side effects require reconciliation.

See `contracts/job-event.schema.json` for a proposed event envelope. Stable English reason codes are translated by clients. Events contain metadata only; artifacts and private messages use separately authorized endpoints. Never expose raw logs or another user's identity in queue feedback.
