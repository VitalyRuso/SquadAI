# SquadAI public address

Provisioned entry point: https://squadai.squadai-network.workers.dev

Migration status: deployed, but public reachability and real inference are not yet
verified. The existing public ingress remains active until these checks pass.

This Worker forwards requests through a scoped Cloudflare Workers VPC Service to
Ubuntu's loopback gateway at port 8766. It does not use a personal-domain origin.
The existing chat tokens, ownership checks and SQLite history remain on Ubuntu.
Node enrollment and heartbeats use their existing private SSH connections; the
public entry point does not accept node heartbeats.

The account and service IDs in `wrangler.jsonc` identify this deployment; they are
not credentials. Another account needs its own VPC Service, binding ID and
workers.dev subdomain. Never commit OAuth tokens or tunnel credentials.

## Check and deploy

Use a Node.js version supported by Wrangler, authenticate with account/user read,
Workers Scripts Write and Connectivity Directory Admin permissions, then:

```bash
node --test prototype/deploy/cloudflare/worker.test.mjs
npx wrangler whoami
npx wrangler deploy --config prototype/deploy/cloudflare/wrangler.jsonc
```

The service binding is limited to the configured gateway host and port. The tunnel
must support Workers VPC and use QUIC. The gateway must allow its loopback HTTP
host. Keep one gateway process and preserve the existing node admission registry.
Workers VPC is currently a beta service; review Cloudflare's current limits and
pricing before expanding beyond this pilot. No paid plan is enabled by these files.

## Migration checks

Before removing any previous public ingress, verify HTTPS, static assets,
unauthenticated denial, authenticated history, nodes and one real model reply at
the new address. Tokens saved in browser storage do not move between origins;
enter the existing personal token at the new address. Do not copy someone else's
token or expose it in a URL.

After validation, back up the tunnel config, remove only SquadAI's old public
hostname ingress, validate and restart the tunnel. Preserve unrelated ingress
rules, especially Jano and music. Verify the old hostname no longer serves SquadAI
and all private node connections still work. Update deployment notes and links.

References: [Workers VPC](https://developers.cloudflare.com/workers-vpc/) and
[workers.dev routing](https://developers.cloudflare.com/workers/configuration/routing/workers-dev/).
