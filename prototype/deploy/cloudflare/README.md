# SquadAI public address

Public entry point: https://squadai-network.pages.dev

Verified on 2026-12-13: HTTPS, static assets, unauthenticated denial, authenticated
history and nodes, and a real Qwen3.5 reply through the new address. The original
workers.dev entry point could not be reached from the home network, so it is
disabled. Pages calls the Worker through a service binding instead of that URL.

Request path:

```text
Browser -> Pages -> private squadai Worker -> scoped VPC Service -> Ubuntu 127.0.0.1:8766
```

This path does not use a personal-domain origin. Chat tokens, ownership checks and
SQLite history remain on Ubuntu. Private node SSH connections and enrollment are
unchanged. The public entry point blocks the SSH heartbeat route. HTTPS nodes use
separately authenticated POST requests to /api/nodes/poll and /api/nodes/result.

The account and service IDs in the configuration are identifiers, not credentials.
Another account needs its own VPC Service and binding IDs. Never commit OAuth
tokens or tunnel credentials. The Worker has no public workers.dev or preview URL.

## Check and deploy

Use a Node.js version supported by Wrangler. Authenticate with account/user read,
Workers Scripts Write, Connectivity Directory Admin and Pages Write permissions:

```bash
node --test prototype/deploy/cloudflare/worker.test.mjs prototype/deploy/cloudflare/pages.test.mjs
npx wrangler whoami
npx wrangler deploy --config prototype/deploy/cloudflare/wrangler.jsonc
cd prototype/deploy/cloudflare/pages
npx wrangler pages deploy site --project-name squadai-network --branch feature/local-ai-chat --commit-dirty=true --force
```

Wrangler 4.173.1 redirects Pages commands to a Worker deployment unless `--force`
is given. Use the command above to keep the reachable pages.dev entry point. The
Pages config intentionally omits `account_id`; select the authenticated account
or set `CLOUDFLARE_ACCOUNT_ID` in the environment. The production branch for this
pilot is `feature/local-ai-chat`, not the mock demo on main.

The service binding reaches only the configured gateway host and port. The tunnel
must support Workers VPC and use QUIC. The gateway must allow its loopback HTTP
host. Keep one gateway process and preserve the node admission registry.
Workers VPC is currently beta; review current limits and pricing before expanding
beyond this pilot. No paid plan is enabled by these files.

## Migration and rollback

Tokens saved in browser storage do not move between origins; enter the existing
personal token at the new address. Never include a token in a URL.

Remove only SquadAI's old public ingress after testing the new address. Keep a
backup of the tunnel configuration and preserve other ingress rules, especially
Jano and music. Validate and restart the tunnel, then verify private nodes still
work and the old hostname no longer serves the chat. Restoring the previous
tunnel config and restarting is the rollback; the database is not moved.

References: [Pages service bindings](https://developers.cloudflare.com/pages/functions/wrangler-configuration/),
[Workers VPC](https://developers.cloudflare.com/workers-vpc/) and
[workers.dev routing](https://developers.cloudflare.com/workers/configuration/routing/workers-dev/).
