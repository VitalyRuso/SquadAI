// The binding reaches only the registered gateway service, never a user-supplied host.
export default {
  async fetch(request, env) {
    const publicUrl = new URL(request.url);
    if (publicUrl.pathname === '/api/nodes/heartbeat') {
      return new Response('Not found', { status: 404 });
    }
    const target = new URL('http://127.0.0.1:8766');
    target.pathname = publicUrl.pathname;
    target.search = publicUrl.search;
    const upstream = new Request(target, request);
    upstream.headers.set('Host', target.host);
    try {
      const response = await env.GATEWAY.fetch(upstream, { redirect: 'manual' });
      const headers = new Headers(response.headers);
      headers.set('Cache-Control', 'no-store');
      const location = headers.get('Location');
      if (location) {
        const redirect = new URL(location, target);
        if (redirect.origin === target.origin) {
          redirect.protocol = publicUrl.protocol;
          redirect.hostname = publicUrl.hostname;
          redirect.port = publicUrl.port;
          headers.set('Location', redirect.href);
        }
      }
      return new Response(response.body, { status: response.status, statusText: response.statusText, headers });
    } catch {
      return new Response('SquadAI coordinator unavailable. Please retry shortly.', {
        status: 502, headers: { 'Cache-Control': 'no-store' },
      });
    }
  },
};
