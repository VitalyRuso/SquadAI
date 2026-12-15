'use strict';

// Model output is untrusted. Render Markdown with DOM nodes, never innerHTML.
const $ = id => document.getElementById(id);
const state = { chats: [], active: null, messages: [], busy: false, token: '', epoch: 0, authenticated: false, polling: false };
try { state.token = sessionStorage.getItem('squadai.token') || ''; } catch { /* Storage may be disabled. */ }

function el(tag, className = '', text = '') {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text) node.textContent = text;
  return node;
}
function showNotice(message = '') {
  $('notice').textContent = message;
  $('notice').hidden = !message;
}
function lockSession() {
  state.epoch++;
  state.authenticated = false;
  state.token = '';
  state.chats = [];
  state.messages = [];
  state.active = null;
  $('prompt').value = '';
  $('nodes').replaceChildren(el('span', 'muted', 'Locked'));
  $('lock').hidden = true;
  try { sessionStorage.removeItem('squadai.token'); } catch { /* Storage may be disabled. */ }
  renderChats(); renderMessages(); updateControls();
  if (!$('auth-dialog').open) $('auth-dialog').showModal();
}
async function api(path, options = {}) {
  const headers = { Accept: 'application/json' };
  if (state.token) headers.Authorization = `Bearer ${state.token}`;
  if (options.body !== undefined) headers['Content-Type'] = 'application/json';
  const epoch = state.epoch;
  let response;
  try {
    response = await fetch(`/api${path}`, { method: options.method || 'GET', headers,
      body: options.body === undefined ? undefined : JSON.stringify(options.body), cache: 'no-store' });
  } catch { throw new Error('Gateway is unreachable. Check your network connection.'); }
  if (epoch !== state.epoch) throw new Error('Session changed.');
  if (response.status === 401) {
    lockSession();
    const error = new Error('A valid chat access token is required.');
    error.status = 401;
    throw error;
  }
  if (response.status === 204) return null;
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const error = new Error(typeof data?.detail === 'string' ? data.detail : `Request failed (HTTP ${response.status}).`);
    error.status = response.status;
    throw error;
  }
  return data;
}
function inline(parent, text) {
  // Limited Markdown: inline code, bold, emphasis; raw HTML remains literal text.
  const pattern = /(`[^`\n]+`|\*\*[^*\n]+\*\*|\*[^*\n]+\*)/g;
  let cursor = 0;
  for (const match of text.matchAll(pattern)) {
    parent.append(document.createTextNode(text.slice(cursor, match.index)));
    const token = match[0];
    if (token.startsWith('`')) parent.append(el('code', '', token.slice(1, -1)));
    else if (token.startsWith('**')) parent.append(el('strong', '', token.slice(2, -2)));
    else parent.append(el('em', '', token.slice(1, -1)));
    cursor = match.index + token.length;
  }
  parent.append(document.createTextNode(text.slice(cursor)));
}
async function copyCode(code, button) {
  try {
    if (navigator.clipboard && window.isSecureContext) await navigator.clipboard.writeText(code);
    else {
      const area = el('textarea'); area.value = code; area.className = 'sr-only';
      document.body.append(area); area.select();
      try { if (!document.execCommand('copy')) throw new Error('Copy unavailable'); }
      finally { area.remove(); }
    }
    button.textContent = 'Copied';
  } catch { button.textContent = 'Select to copy'; }
  setTimeout(() => { button.textContent = 'Copy'; }, 1800);
}
function markdown(parent, text) {
  const lines = text.replace(/\r\n?/g, '\n').split('\n');
  let i = 0;
  const boundary = line => !line.trim() || /^\s*```/.test(line) || /^#{1,6}\s/.test(line) || /^\s*(?:[-*]|\d+\.)\s+/.test(line);
  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) { i++; continue; }
    const fence = line.match(/^\s*```\s*([^`]*)$/);
    if (fence) {
      const block = el('div', 'code-block'); const head = el('div', 'code-head');
      const buffer = []; i++;
      while (i < lines.length && !/^\s*```\s*$/.test(lines[i])) buffer.push(lines[i++]);
      if (i < lines.length) i++;
      const code = buffer.join('\n'); const copy = el('button', 'quiet', 'Copy'); copy.type = 'button';
      copy.addEventListener('click', () => copyCode(code, copy));
      head.append(el('span', '', fence[1].trim() || 'Code'), copy);
      const pre = el('pre'); pre.append(el('code', '', code)); block.append(head, pre); parent.append(block); continue;
    }
    const heading = line.match(/^(#{1,6})\s+(.+)$/);
    if (heading) { const h = el(`h${Math.min(4, heading[1].length + 1)}`); inline(h, heading[2]); parent.append(h); i++; continue; }
    const unordered = /^\s*[-*]\s+/.test(line); const ordered = /^\s*\d+\.\s+/.test(line);
    if (unordered || ordered) {
      const list = el(ordered ? 'ol' : 'ul'); const matcher = ordered ? /^\s*\d+\.\s+(.+)$/ : /^\s*[-*]\s+(.+)$/;
      while (i < lines.length) {
        const item = lines[i].match(matcher); if (!item) break;
        const li = el('li'); inline(li, item[1]); list.append(li); i++;
      }
      if (!list.children.length) { const p = el('p'); inline(p, lines[i++]); parent.append(p); } else parent.append(list);
      continue;
    }
    const paragraph = [line]; i++;
    while (i < lines.length && !boundary(lines[i])) paragraph.push(lines[i++]);
    const p = el('p'); inline(p, paragraph.join('\n')); parent.append(p);
  }
}
function renderMessages() {
  const feed = $('feed'); feed.replaceChildren();
  if (!state.messages.length) {
    const empty = el('div', 'empty'); empty.append(el('span', 'brand-mark', 'S'), el('h2', '', 'Your local AI squad'),
      el('p', '', 'Start a conversation. SquadAI will route your request to an available GPU on your network.'));
    feed.append(empty);
  }
  for (const message of state.messages) {
    const article = el('article', `message ${message.role === 'user' ? 'user' : 'assistant'}`);
    const meta = el('div', 'meta'); meta.append(el('strong', '', message.role === 'user' ? 'You' : 'SquadAI'));
    if (message.node_name) meta.append(el('span', 'gpu-tag', message.node_name));
    if (message.model_name) meta.append(el('span', 'gpu-tag', message.model_name));
    const bubble = el('div', 'bubble');
    if (message.role === 'user') bubble.textContent = message.content;
    else markdown(bubble, message.content);
    article.append(meta, bubble); feed.append(article);
  }
  if (state.busy) feed.append(el('p', 'muted', 'Processing… The model may need to load. No streaming in this version.'));
  feed.scrollTop = feed.scrollHeight;
  updateControls();
}
function renderChats() {
  $('chats').replaceChildren();
  if (!state.chats.length) $('chats').append(el('p', 'muted', 'No saved chats yet.'));
  for (const chat of state.chats) {
    const row = el('div', `chat-row${state.active === chat.id ? ' active' : ''}`);
    const select = el('button', 'chat-select', chat.title); select.type = 'button'; select.title = chat.title;
    if (state.active === chat.id) select.setAttribute('aria-current', 'page');
    select.disabled = state.busy; select.addEventListener('click', () => selectChat(chat.id));
    const remove = el('button', 'delete', '×'); remove.type = 'button'; remove.setAttribute('aria-label', `Delete ${chat.title}`);
    remove.disabled = state.busy; remove.addEventListener('click', () => deleteChat(chat.id));
    row.append(select, remove); $('chats').append(row);
  }
  $('chat-title').textContent = state.chats.find(chat => chat.id === state.active)?.title || 'New chat';
}
function updateControls() {
  const pending = state.messages.at(-1)?.role === 'user';
  $('prompt').disabled = state.busy || pending || !state.authenticated;
  $('send').disabled = state.busy || pending || !state.authenticated;
  $('new-chat').disabled = state.busy || !state.authenticated;
  $('retry-area').hidden = !pending || state.busy;
  $('retry').disabled = state.busy || !state.authenticated;
  $('lock').disabled = state.busy;
}
function closeSidebar() { $('sidebar').classList.remove('open'); $('menu').setAttribute('aria-expanded', 'false'); }
async function refreshChats() { state.chats = await api('/chats'); renderChats(); }
async function refreshMessages() {
  const chat = state.active;
  if (!chat) { state.messages = []; renderMessages(); return; }
  const messages = await api(`/chats/${encodeURIComponent(chat)}/messages`);
  if (state.active === chat) { state.messages = messages; renderMessages(); }
}
async function selectChat(id) {
  if (state.busy) return;
  state.active = id; state.messages = []; showNotice(); closeSidebar();
  state.busy = true; renderChats(); renderMessages();
  try { await refreshMessages(); }
  catch (error) { showNotice(error.message); }
  finally { state.busy = false; renderChats(); renderMessages(); }
}
async function createChat() {
  const chat = await api('/chats', { method: 'POST' });
  state.active = chat.id; state.messages = [];
  state.chats.unshift(chat); renderChats(); renderMessages(); closeSidebar();
  return chat.id;
}
async function newChat() {
  if (state.busy) return;
  state.busy = true; showNotice(); renderChats(); updateControls();
  try { await createChat(); $('prompt').value = ''; }
  catch (error) { showNotice(error.message); }
  finally { state.busy = false; renderChats(); renderMessages(); $('prompt').focus(); }
}
async function deleteChat(id) {
  if (state.busy || !window.confirm('Delete this chat and all of its messages?')) return;
  state.busy = true; showNotice(); renderChats(); updateControls();
  try {
    await api(`/chats/${encodeURIComponent(id)}`, { method: 'DELETE' });
    state.chats = state.chats.filter(chat => chat.id !== id);
    if (state.active === id) { state.active = null; state.messages = []; }
    await refreshChats();
    if (!state.active && state.chats.length) { state.active = state.chats[0].id; await refreshMessages(); }
  } catch (error) { showNotice(error.message); }
  finally { state.busy = false; renderChats(); renderMessages(); }
}
async function sendMessage(retry = false) {
  if (state.busy || !state.authenticated) return;
  const content = $('prompt').value.trim();
  if (!retry && (!content || state.messages.at(-1)?.role === 'user')) return;
  state.busy = true; showNotice(); renderChats(); updateControls();
  let errorMessage = ''; let submitted = false;
  const previousLastId = state.messages.at(-1)?.id || 0;
  try {
    if (!state.active) await createChat();
    if (!retry) {
      state.messages.push({ role: 'user', content });
      $('prompt').value = '';
    }
    renderMessages(); submitted = true;
    const result = await api(`/chats/${encodeURIComponent(state.active)}/message`, { method: 'POST', body: retry ? { retry: true } : { content } });
    state.messages = [...state.messages.slice(0, -1), result.user_message, result.assistant_message];
  } catch (error) { errorMessage = error.message; }
  finally {
    if (state.authenticated) {
      try {
        await refreshMessages(); await refreshChats();
        if (!retry && errorMessage && !state.messages.some(m => m.id > previousLastId && m.role === 'user' && m.content === content)) $('prompt').value = content;
      } catch (error) {
        errorMessage = errorMessage || error.message;
        if (!retry && submitted && state.messages.at(-1)?.role === 'user') errorMessage += ' Reopen this chat to reconcile its saved history.';
      }
    }
    state.busy = false; renderChats(); renderMessages(); showNotice(errorMessage);
    if (!$('prompt').disabled) $('prompt').focus();
  }
}
async function pollNodes() {
  if (state.polling || !state.authenticated) return;
  state.polling = true;
  try {
    const nodes = await api('/nodes'); const panel = $('nodes'); panel.replaceChildren();
    if (!nodes.length) panel.append(el('span', 'muted', 'No GPU nodes registered'));
    for (const node of nodes) {
      const status = ['online', 'in_game', 'offline'].includes(node.status) ? node.status : 'offline';
      const pill = el('div', `pill ${status}`); pill.title = `${node.name} · Last seen: ${new Date(node.last_seen).toLocaleString('en-GB')}`;
      const label = status === 'online' ? (node.busy ? 'Online · Busy' : 'Online') : status === 'in_game' ? 'In Game' : 'Offline';
      const hardware = node.endpoint_url?.startsWith('pull://') ? `${node.name} · ${node.gpu_model}` : node.gpu_model;
      pill.append(el('span', 'dot'), el('strong', '', hardware), el('span', 'pill-status', label)); panel.append(pill);
    }
  } catch (error) {
    if (state.authenticated) $('nodes').replaceChildren(el('span', 'muted', 'Cluster status unavailable'));
  } finally { state.polling = false; }
}
async function initialize() {
  try {
    await refreshChats(); state.authenticated = true; $('lock').hidden = !state.token;
    const runtime = await api('/runtime');
    $('runtime').textContent = runtime.configured_model || 'Model selected by the gateway';
    $('runtime').title = `Context: ${runtime.context_tokens || 'server default'} tokens · Output: ${runtime.max_output_tokens} tokens · Tools: none`;
    if ($('auth-dialog').open) $('auth-dialog').close();
    if (state.chats.length) { state.active = state.chats[0].id; await refreshMessages(); }
    renderChats(); renderMessages(); await pollNodes();
  } catch (error) {
    if (error.status !== 401) showNotice(error.message);
    updateControls();
  }
}
$('auth-dialog').addEventListener('cancel', event => event.preventDefault());
$('auth-form').addEventListener('submit', async event => {
  event.preventDefault(); const candidate = $('token').value.trim(); $('token').value = '';
  if (!candidate) return;
  state.token = candidate; $('auth-error').hidden = true;
  try {
    await api('/chats');
    try { sessionStorage.setItem('squadai.token', candidate); } catch { /* Storage may be disabled. */ }
    await initialize();
  } catch (error) { $('auth-error').textContent = error.message; $('auth-error').hidden = false; }
});
$('lock').addEventListener('click', lockSession);
$('new-chat').addEventListener('click', newChat);
$('menu').addEventListener('click', () => { const open = $('sidebar').classList.toggle('open'); $('menu').setAttribute('aria-expanded', String(open)); });
$('composer').addEventListener('submit', event => { event.preventDefault(); sendMessage(); });
$('prompt').addEventListener('keydown', event => { if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) { event.preventDefault(); $('composer').requestSubmit(); } });
$('retry').addEventListener('click', () => sendMessage(true));
updateControls(); renderMessages(); initialize();
setInterval(pollNodes, 5000);
// Retry initialization after a startup network failure, but never bypass the token dialog.
setInterval(() => { if (!state.authenticated && !$('auth-dialog').open && !state.busy) initialize(); }, 5000);
