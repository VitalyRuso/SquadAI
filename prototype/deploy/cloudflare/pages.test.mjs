import { test } from 'node:test';
import assert from 'node:assert/strict';
import pages from './pages/site/_worker.js';
import worker from './worker.mjs';

test('Pages reaches the private gateway without calling workers.dev', async () => {
  const request = new Request('https://squadai-network.pages.dev/api/chats', {
    headers: { Authorization: 'Bearer personal-token' },
  });
  const response = await pages.fetch(request, { SQUADAI: { fetch: forwarded => {
    assert.equal(forwarded, request);
    return worker.fetch(forwarded, { GATEWAY: { fetch: async upstream => {
      assert.equal(upstream.url, 'http://127.0.0.1:8766/api/chats');
      assert.equal(upstream.headers.get('Authorization'), 'Bearer personal-token');
      return new Response('[]', { headers: { 'Content-Type': 'application/json' } });
    } } });
  } } });
  assert.equal(response.status, 200);
  assert.equal(await response.text(), '[]');
});
