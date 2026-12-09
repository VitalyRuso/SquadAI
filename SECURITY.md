# Security policy

SquadAI is currently a private pre-alpha project. The legacy prototype is LAN-only and not approved for public deployment.

Report vulnerabilities privately to the repository maintainers, not in public issues. Include affected revision, reproduction steps using synthetic data, impact and suggested mitigation. Never include credentials or another user's content.

## Release blockers

- Cross-account access to messages, artifacts, jobs or device sessions.
- Unauthenticated worker registration or acceptance of stale lease results.
- Workspace escape, shell injection, arbitrary network access from tools, or secret disclosure.
- Unauthorized wake/sleep or interference with gaming priority.
- Untrusted web content modifying agent permissions or triggering sensitive actions.

## Trust model

The gateway and participating GPU hosts process plaintext inference requests; this is not end-to-end encryption against node administrators. Use encrypted transport, individual revocable device credentials, minimal retention, trusted-node routing for sensitive tasks, and explicit consent. Do not send private legal records, secrets or proprietary code to untrusted hosts. Never expose inference servers or desktop executors directly to the internet. Private search is opt-in and fail-closed; it is not guaranteed anonymous.
