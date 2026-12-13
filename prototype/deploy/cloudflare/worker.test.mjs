import { test } from 'node:test';
import assert from 'node:assert/strict';
import worker from './worker.mjs';

test('preserves authenticated chat requests and pins the destination', async () => {
  const request = new Request('https://squadai.example/api/chats?owner=test', {
    method: 'POST', headers: { Authorization: 'Bearer personal-token', 'Content-Type': 'application/json' },
    body: '{"title":"test"}',
  });
  const response = await worker.fetch(request, { GATEWAY: { async fetch(upstream, options) {
    assert.equal(upstream.url, 'http://127.0.0.1:8766/api/chats?owner=test');
    assert.equal(upstream.headers.get('Host'), '127.0.0.1:8766');
    assert.equal(upstream.headers.get('Authorization'), 'Bearer personal-token');
    assert.equal(upstream.method, 'POST');
    assert.equal(await upstream.text(), '{"title":"test"}');
    assert.equal(options.redirect, 'manual');
    return new Response('reply', { status: 201 });
  } } });
  assert.equal(response.status, 201);
  assert.equal(response.headers.get('Cache-Control'), 'no-store');
  assert.equal(await response.text(), 'reply');
});
test('keeps worker admission private', async () => {
  assert.equal((await worker.fetch(new Request('https://squadai.example/api/nodes/heartbeat'), {})).status, 404);
});
test('rewrites gateway redirects without exposing private addresses', async () => {
  const response = await worker.fetch(new Request('https://squadai.example/api/chats/'), {
    GATEWAY: { fetch: async () => new Response(null, { status: 307, headers: { Location: 'http://127.0.0.1:8766/api/chats' } }) },
  });
  assert.equal(response.headers.get('Location'), 'https://squadai.example/api/chats');
});
test('reports tunnel outages without exposing internal errors', async () => {
  const response = await worker.fetch(new Request('https://squadai.example/'), {
    GATEWAY: { fetch: async () => { throw new Error('private connection details'); } },
  });
  assert.equal(response.status, 502);
  assert.ok(!(await response.text()).includes('private connection details'));
});
