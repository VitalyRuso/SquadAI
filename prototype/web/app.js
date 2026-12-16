'use strict';

// Model output is untrusted. Render Markdown with DOM nodes, never innerHTML.
const $ = id => document.getElementById(id);
const state = { nodes: [], target: '', model: '', defaultModel: '', chats: [], active: null, messages: [], busy: false, token: '', epoch: 0, authenticated: false, polling: false };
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
  state.nodes = []; state.target = ''; state.model = ''; state.defaultModel = '';
  $('catalog-dialog').close(); $('catalog-model').replaceChildren(); $('network-tree').replaceChildren();
  $('catalog-detail').replaceChildren(); $('suggestion').textContent = ''; $('projection').replaceChildren(); $('split-info').textContent = '';
  simulations.length = 0; catalogItems = []; capacityKey = '';
  state.chats = [];
  state.messages = [];
  state.active = null;
  $('prompt').value = '';
  $('nodes').replaceChildren(el('span', 'muted', 'Bloqueado'));
  $('lock').hidden = $('monitor').hidden = true;
  $('monitor-dialog').close();
  $('monitor-summary').replaceChildren(); $('monitor-cards').replaceChildren();
  $('monitor-time').textContent = '';
  $('my-pcs').hidden = $('settings').hidden = true;
  $('devices').replaceChildren();
  $('pair-dialog').close(); $('admin-dialog').close();
  $('sender-label').textContent = '';
  $('email-form').reset();
  if (!$('auth-dialog').open) authOptions();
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
      body: options.body === undefined ? undefined : JSON.stringify(options.body), cache: 'no-store',
      signal: path === '/nodes' ? AbortSignal.timeout(8000) : undefined });
  } catch { throw new Error('No se puede conectar al servidor. Comprueba tu conexión.'); }
  if (epoch !== state.epoch) throw new Error('Session changed.');
  if (response.status === 401) {
    lockSession();
    const error = new Error('Necesitas un token de acceso válido.');
    error.status = 401;
    throw error;
  }
  if (response.status === 204) return null;
  const data = await response.json().catch(() => null);
  if (epoch !== state.epoch) throw new Error('Session changed.');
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
    button.textContent = 'Copiado';
  } catch { button.textContent = 'Selecciona para copiar'; }
  setTimeout(() => { button.textContent = 'Copiar'; }, 1800);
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
      const code = buffer.join('\n'); const copy = el('button', 'quiet', 'Copiar'); copy.type = 'button';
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
    const empty = el('div', 'empty'); empty.append(el('span', 'brand-mark', 'S'), el('h2', '', '¿En qué te puedo ayudar?'),
      el('p', '', 'Escribe tu primer mensaje. Un equipo disponible de la red procesará la conversación.'));
    feed.append(empty);
  }
  for (const message of state.messages) {
    const article = el('article', `message ${message.role === 'user' ? 'user' : 'assistant'}`);
    const meta = el('div', 'meta'); meta.append(el('strong', '', message.role === 'user' ? 'Tú' : 'SquadAI'));
    if (message.node_name) meta.append(el('span', 'gpu-tag', message.node_name));
    if (message.gpu_model && message.gpu_model !== message.node_name) meta.append(el('span', 'gpu-tag', message.gpu_model));
    if (message.model_name) meta.append(el('span', 'gpu-tag', message.model_name));
    const bubble = el('div', 'bubble');
    if (message.role === 'user') bubble.textContent = message.content;
    else markdown(bubble, message.content);
    article.append(meta, bubble); feed.append(article);
  }
  if (state.busy) feed.append(el('p', 'muted generating', 'Generando respuesta… La primera vez puede tardar un poco.'));
  feed.scrollTop = feed.scrollHeight;
  updateControls();
}
function renderChats() {
  $('chats').replaceChildren();
  if (!state.chats.length) $('chats').append(el('p', 'muted', 'Aún no tienes chats.'));
  for (const chat of state.chats) {
    const row = el('div', `chat-row${state.active === chat.id ? ' active' : ''}`);
    const select = el('button', 'chat-select', chat.title); select.type = 'button'; select.title = chat.title;
    if (state.active === chat.id) select.setAttribute('aria-current', 'page');
    select.disabled = state.busy; select.addEventListener('click', () => selectChat(chat));
    const remove = el('button', 'delete', '×'); remove.type = 'button'; remove.setAttribute('aria-label', `Eliminar ${chat.title}`);
    remove.disabled = state.busy; remove.addEventListener('click', () => deleteChat(chat.id));
    row.append(select, remove); $('chats').append(row);
  }
  $('chat-title').textContent = state.chats.find(chat => chat.id === state.active)?.title || 'Nuevo chat';
}
function canAnswer(node) {
  return node && node.status === 'online' && node.sharing && !node.busy;
}
function modelLabel(model) {
  if (model?.startsWith('dist-')) return model.slice(5) + ' · Distribuido';
  return model === 'squadai-qwen3.5:9b-8k' ? 'Qwen3.5 9B · 8K' : model || 'Predeterminado';
}
function targetProblem() {
  const candidates = state.nodes.filter(n => !state.target || n.node_id === state.target);
  if (state.target && !canAnswer(candidates[0])) return 'Este equipo no está disponible. Espera o elige otro.';
  if (!state.model || candidates.some(n => canAnswer(n) && n.models.includes(state.model))) return '';
  if (candidates.some(n => n.models.includes(state.model))) return 'Los equipos con este modelo están ocupados o en pausa.';
  return 'Modelo no disponible. Cambia de modelo o de PC.';
}
function renderModels() {
  const picker = $('model');
  const models = new Set([state.defaultModel, ...state.nodes.flatMap(n => n.models), state.model].filter(Boolean));
  if (!models.size) models.add('');
  for (const option of [...picker.options]) {
    if (!models.has(option.value)) option.remove();
  }
  for (const model of models) {
    let option = [...picker.options].find(o => o.value === model);
    if (!option) { option = new Option('', model); picker.add(option); }
    const supported = state.nodes.some(n => (!state.target || n.node_id === state.target) && n.models.includes(model));
    const label = modelLabel(model) + (model && !supported ? ' · No disponible' : '');
    if (option.text !== label) option.text = label;
    option.disabled = Boolean(model && !supported);
  }
  if (!state.model && models.size) state.model = picker.options[0].value;
  if (picker.value !== state.model) picker.value = state.model;
  $('runtime').textContent = state.model || 'Predeterminado';
}
$('model').onchange = () => {
  state.model = $('model').value;
  showNotice(); updateControls();
};

function renderTargets() {
  const picker = $('target');
  const ids = new Set(state.nodes.map(n => n.node_id));
  if (state.target) ids.add(state.target);
  for (const option of [...picker.options]) {
    if (option.value && !ids.has(option.value)) option.remove();
  }
  for (const id of ids) {
    const node = state.nodes.find(n => n.node_id === id);
    let option = [...picker.options].find(o => o.value === id);
    if (!option) { option = new Option('', id); picker.add(option); }
    const duplicate = node && state.nodes.some(n => n.node_id !== id && n.name === node.name);
    const name = duplicate ? node.name + ' (' + id + ')' : node?.name;
    const label = node ? [name, node.gpu_model, deviceState(node)].join(' · ') : 'Equipo no disponible';
    if (option.text !== label) option.text = label;
    option.disabled = !canAnswer(node);
  }
  if (picker.value !== state.target) picker.value = state.target;
}
$('target').onchange = () => {
  state.target = $('target').value;
  showNotice(); updateControls();
};

function updateControls() {
  renderTargets();
  renderModels();
  const problem = state.busy ? '' : targetProblem();
  const blocked = Boolean(problem);
  $('model').disabled = $('target').disabled = state.busy || !state.authenticated;
  $('catalog').disabled = !state.authenticated;
  $('target-hint').classList.toggle('blocked', blocked);
  const hint = problem || 'El equipo elegido recibe el historial del chat.';
  if ($('target-hint').textContent !== hint) $('target-hint').textContent = hint;
  const pending = state.messages.at(-1)?.role === 'user';
  $('prompt').disabled = state.busy || pending || !state.authenticated;
  $('send').disabled = state.busy || pending || !state.authenticated || blocked;
  $('new-chat').disabled = state.busy || !state.authenticated;
  $('retry-area').hidden = !pending || state.busy;
  $('retry').disabled = state.busy || !state.authenticated || blocked;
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
async function openChat(chat) {
  state.model = chat.model_name || state.defaultModel;
  state.target = chat.preferred_node_id || '';
  state.active = chat.id; state.messages = [];
  renderChats(); renderMessages();
  await refreshMessages();
}
async function selectChat(chat) {
  if (state.busy) return;
  state.busy = true; showNotice(); closeSidebar();
  try { await openChat(chat); }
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
  try { await createChat(); state.target = ''; state.model = state.defaultModel; $('prompt').value = ''; }
  catch (error) { showNotice(error.message); }
  finally { state.busy = false; renderChats(); renderMessages(); $('prompt').focus(); }
}
async function deleteChat(id) {
  if (state.busy || !window.confirm('¿Eliminar el chat y todos sus mensajes?')) return;
  state.busy = true; showNotice(); renderChats(); updateControls();
  try {
    await api(`/chats/${encodeURIComponent(id)}`, { method: 'DELETE' });
    state.chats = state.chats.filter(chat => chat.id !== id);
    if (state.active === id) { state.active = null; state.messages = []; state.target = ''; state.model = state.defaultModel; }
    await refreshChats();
    if (!state.active && state.chats.length) await openChat(state.chats[0]);
  } catch (error) { showNotice(error.message); }
  finally { state.busy = false; renderChats(); renderMessages(); }
}
async function sendMessage(retry = false) {
  if (state.busy || !state.authenticated || targetProblem()) return;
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
    setTimeout(pollNodes, 350);
    const body = retry ? { retry: true } : { content };
    body.node_id = state.target || null;
    if (state.model) body.model = state.model;
    const result = await api(`/chats/${encodeURIComponent(state.active)}/message`, { method: 'POST', body });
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
    state.busy = false; renderChats(); renderMessages(); showNotice(errorMessage); pollNodes();
    if (!$('prompt').disabled) $('prompt').focus();
  }
}
function deviceState(node) {
  if (node.busy) return node.claimed ? 'Respondiendo' : 'Asignado';
  if (node.status === 'offline') return 'Sin conexión';
  if (!node.sharing) return 'En pausa';
  return node.status === 'in_game' ? 'Pausa local' : 'Disponible';
}

function duration(seconds) {
  if (seconds == null) return '—';
  if (seconds < 60) return seconds + ' s';
  if (seconds < 3600) return Math.floor(seconds / 60) + ' min';
  return Math.floor(seconds / 3600) + ' h ' + Math.floor(seconds % 3600 / 60) + ' min';
}

function stat(label, value) {
  const box = el('div', 'stat');
  box.append(el('span', 'muted', label), el('strong', '', value == null ? '—' : String(value)));
  return box;
}

function meter(label, used, total = 100) {
  const box = el('div', 'meter');
  const present = used != null && total > 0;
  const gib = mib => (mib / 1024).toLocaleString('es-ES', { maximumFractionDigits: 1 });
  const value = !present ? '—' : label === 'RAM' || label === 'VRAM' ? gib(used) + ' / ' + gib(total) + ' GiB' : Math.round(used) + ' %';
  box.append(el('span', '', label), el('strong', '', value));
  if (present) {
    const bar = el('progress');
    bar.setAttribute('aria-label', label);
    bar.max = total; bar.value = used;
    box.append(bar);
  }
  return box;
}

const simulations = [];
let catalogItems = [];
let capacityKey = '';
function selectedItem() {
  return catalogItems.find(item => item.model === $('catalog-model').value);
}

function renderCapacity() {
  const item = selectedItem();
  if (!item) return;
  const pcs = [...state.nodes, ...simulations];
  const groups = state.nodes.filter(n => n.models.includes('dist-' + item.source));
  const group = groups.find(canAnswer) || groups[0];
  const split = splitEstimate(item, pcs);
  const gib = n => n.toLocaleString('es-ES', {maximumFractionDigits: 1}) + ' GiB';
  const projection = split.count < 2 ? 'Se necesitan al menos dos GPU disponibles para estimar la VRAM conjunta.' :
    split.count + ' GPU · ' + gib(split.total) + ' libres · ' +
      (split.missing ? 'faltan ' + gib(Math.ceil(split.missing * 10) / 10) : 'memoria estimada suficiente');
  const summary = group ? group.name + ' · ' + deviceState(group) :
    (simulations.length ? 'Reparto simulado · ' : 'Reparto estimado · ') + projection;
  if ($('split-info').textContent !== summary) $('split-info').textContent = summary;
  // Do not replace focused controls on every utilization sample.
  const key = JSON.stringify([item, state.busy, state.target, pcs.map(pc => [pc.name, pc.gpu_model, pc.status,
    pc.sharing, pc.busy, pc.models, pc.metrics?.vram_total, pc.metrics?.ram_total, pc.disk_free_gib])]);
  if (capacityKey === key) return;
  capacityKey = key;
  const recommendation = suggestModel(catalogItems, pcs);
  const suggest = $('suggestion');
  suggest.replaceChildren();
  if (recommendation) {
    const pick = el('button', 'model-link', recommendation.source);
    pick.type = 'button';
    pick.onclick = () => { $('catalog-model').value = recommendation.model; renderCapacity(); };
    suggest.append('Novedad sugerida por memoria y disco', el('br'), pick);
  } else suggest.textContent = 'Sin novedades con memoria y disco suficientes confirmados.';
  const detail = $('catalog-detail');
  if (detail.dataset.model !== item.model) $('copy-model').textContent = 'Copiar identificador';
  detail.dataset.model = item.model;
  const source = el('a', 'model-link', 'Ficha en Ollama ↗');
  source.href = 'https://ollama.com/library/' + item.source;
  source.target = '_blank'; source.rel = 'noopener noreferrer';
  const size = item.bytes / 1024 ** 3;
  detail.replaceChildren(el('h3', '', item.source), source,
    stat('Descarga aproximada', (item.bytes / 1e9).toLocaleString('es-ES', { maximumFractionDigits: 2 }) + ' GB'),
    stat('VRAM estimada · 8K', (Math.ceil((size + 2) * 10) / 10).toLocaleString('es-ES') + ' GiB'));
  const tree = $('network-tree');
  tree.replaceChildren();
  let ready = 0, potential = 0;
  for (const pc of pcs) {
    const fit = estimatePC(item, pc);
    if (fit.ready) ready++;
    if (fit.potential) potential++;
    const card = el('div', 'branch' + (pc.virtual ? ' virtual' : ''));
    const row = el('div', 'node-heading');
    row.append(el('strong', '', pc.name), el('span', fit.ready || fit.potential ? 'match' : 'muted', fit.label));
    if (pc.virtual) {
      const remove = el('button', 'quiet', '×');
      remove.type = 'button'; remove.setAttribute('aria-label', 'Quitar ' + pc.name);
      remove.onclick = () => { simulations.splice(simulations.indexOf(pc), 1); renderCapacity(); };
      row.append(remove);
    }
    const specs = [pc.gpu_model];
    if (!pc.virtual && pc.metrics?.vram_total) specs.push((pc.metrics.vram_total / 1024).toLocaleString('es-ES', {maximumFractionDigits:1}) + ' GiB VRAM');
    if (!pc.virtual && pc.metrics?.ram_total) specs.push((pc.metrics.ram_total / 1024).toLocaleString('es-ES', {maximumFractionDigits:1}) + ' GiB RAM');
    if (!pc.virtual && pc.disk_free_gib != null) specs.push(pc.disk_free_gib + ' GiB libres');
    card.append(row, el('div', 'muted', specs.join(' · ')), el('div', 'fit-detail', fit.detail));
    tree.append(card);
  }
  if (!pcs.length) tree.append(el('p', '', 'Sin equipos. Añade uno simulado para explorar la capacidad.'));
  $('projection').replaceChildren(stat('Listos ahora', ready), stat('Tras instalar · con simulación', potential));
  const usable = state.nodes.some(n => (!state.target || n.node_id === state.target) && canAnswer(n) && n.models.includes(item.model));
  $('use-model').disabled = state.busy;
  const distributed = !usable && canAnswer(group);
  $('use-model').textContent = distributed ? 'Usar modelo distribuido' : usable ? 'Usar en este chat' : ready ? 'Usar con PC automático' : 'Ver cómo instalar';
  $('use-model').dataset.action = distributed ? 'split' : usable ? 'use' : ready ? 'auto' : 'install';
}
$('catalog').onclick = async () => {
  $('catalog-dialog').showModal();
  $('catalog-dialog').scrollTop = 0;
  $('copy-model').textContent = 'Copiar identificador';
  $('catalog-time').textContent = 'Consultando el catálogo local de Ollama…';
  $('catalog-model').disabled = $('use-model').disabled = true;
  $('install-info').open = false;
  try {
    const result = await api('/models');
    catalogItems = result.items; capacityKey = '';
    const preferred = suggestModel(catalogItems, [...state.nodes, ...simulations]);
    const options = catalogItems.map(item => new Option((item.recent ? 'Nuevo · ' : '') + item.source, item.model));
    $('catalog-model').replaceChildren(...options);
    $('catalog-model').value = preferred?.model || catalogItems.find(item => item.model === state.model)?.model || catalogItems[0].model;
    $('catalog-model').disabled = false;
    $('catalog-time').textContent = result.checked ?
      'Novedades de Ollama · ' + new Date(result.checked * 1000).toLocaleString('es-ES', {dateStyle:'short',timeStyle:'short'}) :
      'Catálogo básico · No se pudieron consultar novedades';
    renderCapacity();
  } catch (error) { $('catalog-time').textContent = error.message; }
};
$('catalog-model').onchange = () => {
  renderCapacity();
};
$('use-model').onclick = () => {
  const action = $('use-model').dataset.action;
  if (action === 'install') {
    $('install-info').open = true;
    $('install-info').scrollIntoView({block: 'nearest'});
    return;
  }
  if (action === 'auto' || action === 'split') state.target = '';
  state.model = action === 'split' ? 'dist-' + selectedItem().source : selectedItem().model;
  $('catalog-dialog').close(); showNotice(); updateControls();
};
$('copy-model').onclick = async () => {
  const source = selectedItem()?.source;
  if (!source) return;
  try { await navigator.clipboard.writeText(source); $('copy-model').textContent = 'Copiado · ' + source; }
  catch { $('copy-model').textContent = source; }
};
let simulationId = 0;
$('simulate').onsubmit = event => {
  event.preventDefault();
  const gpu = $('sim-gpu').valueAsNumber, ram = $('sim-ram').valueAsNumber, disk = $('sim-disk').valueAsNumber;
  simulations.push({virtual:true, name:'PC simulado ' + (++simulationId), status:'online', sharing:true, models:[],
    gpu_model: gpu + ' GiB VRAM · ' + ram + ' GiB RAM · ' + disk + ' GiB libres', disk_free_gib:disk,
    metrics:{vram_total:gpu * 1024, ram_total:ram * 1024}});
  renderCapacity();
};

function renderMonitor(nodes) {
  const active = nodes.filter(n => n.busy);
  const responses = nodes.reduce((sum, n) => sum + n.responses, 0);
  $('monitor-time').textContent = 'Actualizado a las ' + new Date().toLocaleTimeString('es-ES');
  $('monitor-summary').replaceChildren(
    stat('Conectados', nodes.filter(n => n.status !== 'offline').length + ' / ' + nodes.length),
    stat('En uso', active.length), stat('Respuestas', responses));
  const cards = $('monitor-cards');
  cards.replaceChildren();
  if (!nodes.length) cards.append(el('p', '', 'Aún no hay equipos registrados.'));
  for (const n of nodes) {
    const offline = n.status === 'offline';
    const color = n.busy ? 'busy' : offline ? 'offline' : n.sharing ? n.status : 'in_game';
    const card = el('section', 'node-card ' + color);
    const heading = el('div', 'node-heading');
    const status = el('span', 'node-status');
    status.append(el('i', 'dot'), document.createTextNode(deviceState(n)));
    heading.append(el('h3', '', n.name), status);
    card.append(heading, el('div', 'gpu-name', n.gpu_model));
    const last = new Date(n.last_seen).toLocaleString('es-ES', {dateStyle: 'short', timeStyle: 'medium'});
    const timing = n.busy ? (n.active_chat && n.active_chat === state.active ? 'Este chat · ' : 'Solicitud · ') + duration(n.elapsed) :
      offline ? 'Última señal · ' + last : 'Conectado · ' + duration(n.connected_seconds);
    card.append(el('div', 'muted timing', timing));
    if (n.active_model) card.append(el('div', 'gpu-name', 'En uso · ' + n.active_model));
    if (n.models.length) card.append(el('div', 'muted offered', 'Modelos · ' + n.models.join(' · ')));
    const stats = el('div', 'contribution');
    const share = responses ? ' · ' + Math.round(100 * n.responses / responses) + ' %' : '';
    stats.append(stat('Respuestas' + share, n.responses), stat('Tokens de salida', n.output_tokens ? n.output_tokens.toLocaleString('es-ES') : null),
                 stat('Últ. tok/s', n.last_tps?.toLocaleString('es-ES')));
    card.append(stats);
    const m = n.metrics;
    if (m) {
      const grid = el('div', 'measurements');
      grid.append(meter('GPU', m.gpu), meter('VRAM', m.vram_used, m.vram_total),
                  meter('CPU', m.cpu), meter('RAM', m.ram_used, m.ram_total));
      const info = el('div', 'model-info');
      const placement = m.model_gpu == null ? '' : m.model_gpu === 0 ? ' · CPU' : ' · ' + m.model_gpu + ' % en GPU';
      info.append(el('span', '', m.loaded_model ? m.loaded_model + placement : 'Sin modelo detectado'),
                  el('span', '', m.temperature == null ? 'GPU —' : m.temperature + ' °C'));
      card.append(grid, info);
    } else {
      const reason = offline ? 'Sin señal del equipo' : color === 'in_game' ? 'Mediciones en pausa' : 'Sin mediciones. Actualiza y reinicia el nodo.';
      card.append(el('div', 'no-sample muted', reason));
    }
    cards.append(card);
  }
}

$('monitor').onclick = () => {
  $('monitor-time').textContent = 'Consultando equipos…';
  $('monitor-summary').replaceChildren(); $('monitor-cards').replaceChildren();
  $('monitor-dialog').showModal();
  pollNodes();
};

function renderDevices(nodes) {
  const panel = $('devices');
  const owned = nodes.filter(n => n.can_control);
  $('my-pcs').hidden = !owned.length && $('pair').hidden;
  $('share-help').hidden = !owned.length;
  for (const button of [...panel.children]) {
    if (!owned.some(n => n.node_id === button.dataset.id)) button.remove();
  }
  for (const node of owned) {
    let button = [...panel.children].find(b => b.dataset.id === node.node_id);
    if (!button) {
      button = el('button', 'device');
      button.type = 'button';
      button.dataset.id = node.node_id;
      button.setAttribute('role', 'switch');
      button.setAttribute('aria-describedby', 'share-help');
      const info = el('span');
      info.append(el('strong'), el('small'));
      button.append(info, el('i'));
      panel.append(button);
      button.addEventListener('click', async () => {
        button.disabled = true;
        const enabled = button.getAttribute('aria-checked') !== 'true';
        try {
          await api(`/nodes/${encodeURIComponent(button.dataset.id)}/sharing`, { method: 'PUT', body: { enabled } });
          button.setAttribute('aria-checked', String(enabled));
          await pollNodes();
        } catch (error) { showNotice(error.message); }
        finally { button.disabled = false; }
      });
    }
    button.setAttribute('aria-checked', String(node.sharing));
    button.setAttribute('aria-label', `Compartir cómputo de ${node.name} · ${node.gpu_model}`);
    button.querySelector('strong').textContent = node.name;
    const label = deviceState(node);
    button.querySelector('small').textContent = `${node.gpu_model} · ${label}`;
    button.title = button.querySelector('small').textContent;
  }
}

async function pollNodes() {
  if (state.polling || !state.authenticated) return;
  state.polling = true;
  try {
    const nodes = await api('/nodes'); const panel = $('nodes'); panel.replaceChildren();
    state.nodes = nodes; updateControls();
    if ($('catalog-dialog').open) renderCapacity();
    renderDevices(nodes);
    if ($('monitor-dialog').open) renderMonitor(nodes);
    $('monitor').hidden = false;
    const pending = $('feed').querySelector('.generating');
    const current = nodes.find(n => n.busy && n.active_chat && n.active_chat === state.active);
    if (pending) pending.textContent = current ?
      [deviceState(current), current.name, current.gpu_model, current.active_model || state.model, duration(current.elapsed)].join(' · ') : 'Generando respuesta…';
    if (!nodes.length) panel.append(el('span', 'muted', 'No hay equipos registrados'));
    for (const node of nodes) {
      const status = node.busy ? 'busy' : node.status === 'offline' ? 'offline' : !node.sharing ? 'in_game' : node.status;
      const pill = el('div', `pill ${status}`); pill.title = `${node.name} · Última conexión: ${new Date(node.last_seen).toLocaleString('en-GB')}`;
      const label = node.busy ? deviceState(node) : status === 'online' ? 'Online' : status === 'in_game' ? 'En pausa' : 'Offline';
      const hardware = node.endpoint_url?.startsWith('pull://') ? `${node.name} · ${node.gpu_model}` : node.gpu_model;
      pill.append(el('span', 'dot'), el('strong', '', hardware), el('span', 'pill-status', label)); panel.append(pill);
    }
  } catch (error) {
    if (state.authenticated) {
      $('nodes').replaceChildren(el('span', 'muted', 'Red no disponible'));
      $('monitor-time').textContent = 'Conexión perdida. Reintentando…';
      state.nodes = []; updateControls();
      if ($('catalog-dialog').open) renderCapacity();
      $('monitor-summary').replaceChildren(); $('monitor-cards').replaceChildren();
      const pending = $('feed').querySelector('.generating');
      if (pending) pending.textContent = 'Esperando conexión…';
    }
  } finally { state.polling = false; }
}
async function initialize() {
  try {
    await refreshChats(); state.authenticated = true; $('lock').hidden = !state.token;
    const runtime = await api('/runtime');
    if (!state.token) $('share-help').textContent = 'Solo para esta prueba local. Controla tu GPU compartida desde la web de SquadAI.';
    $('pair').hidden = !runtime.can_pair;
    $('settings').hidden = !runtime.sender;
    $('manual-form').hidden = runtime.delivery;
    $('sender-label').textContent = runtime.sender ? `Remitente ${runtime.sender}. ${runtime.delivery ? 'Conectado. Puedes actualizar la clave.' : 'Usa una contraseña de aplicación, nunca la de tu cuenta.'}` : '';
    state.defaultModel = runtime.configured_model || '';
    state.model = state.defaultModel;
    $('runtime').title = `Context: ${runtime.context_tokens || 'server default'} tokens · Output: ${runtime.max_output_tokens} tokens · Tools: none`;
    if ($('auth-dialog').open) $('auth-dialog').close();
    if (state.chats.length) await openChat(state.chats[0]);
    renderChats(); renderMessages(); await pollNodes();
  } catch (error) {
    if (error.status !== 401) showNotice(error.message);
    updateControls();
  }
}
function errorText(id, message = '') {
  $(id).textContent = message;
  $(id).hidden = !message;
}
function authStep(token, code = false) {
  errorText('auth-error');
  $('email-form').hidden = token;
  $('auth-form').hidden = !token;
  $('alternate').textContent = token ? 'Entrar con mi correo' : 'Ya tengo un token';
  $('code-box').hidden = !code;
  $('otp').required = code;
  $('email').readOnly = code && state.delivery;
  $('resend').hidden = !code || !state.delivery;
  $('email-submit').textContent = code ? 'Entrar' : 'Recibir código';
  $('auth-hint').textContent = !state.delivery ? 'Introduce tu correo y el código temporal que te dio el administrador.' :
    code ? 'Si estás invitado, recibirás un código válido durante 10 minutos. Revisa también el correo no deseado.' :
    'Te enviaremos un código de un solo uso al correo de tu invitación.';
  $(token ? 'token' : code && $('email').value ? 'otp' : 'email').focus();
}
async function authOptions() {
  try {
    const options = await api('/auth/options');
    state.delivery = options.delivery;
    $('alternate').hidden = !options.email;
    authStep(!options.email, !options.delivery);
  } catch { authStep(true); }
}
async function login(token) {
  state.token = token;
  await api('/chats');
  try { sessionStorage.setItem('squadai.token', token); } catch { /* Optional storage. */ }
  await initialize();
}
$('auth-dialog').addEventListener('cancel', event => event.preventDefault());
$('alternate').onclick = () => authStep($('auth-form').hidden, !state.delivery);
$('resend').onclick = () => { $('otp').value = ''; authStep(false); };
$('email-form').onsubmit = async event => {
  event.preventDefault();
  const email = $('email').value.trim();
  $('email-submit').disabled = true;
  errorText('auth-error');
  try {
    if ($('code-box').hidden) {
      await api('/auth/request', { method: 'POST', body: { email } });
      authStep(false, true);
    } else {
      const code = $('otp').value.trim();
      $('otp').value = '';
      const result = await api('/auth/verify', { method: 'POST', body: { email, code } });
      await login(result.token);
    }
  } catch (error) { errorText('auth-error', error.message); }
  finally { $('email-submit').disabled = false; }
};
$('auth-form').onsubmit = async event => {
  event.preventDefault();
  const candidate = $('token').value.trim();
  $('token').value = '';
  try { if (candidate) await login(candidate); }
  catch (error) { errorText('auth-error', error.message); }
};
$('lock').onclick = () => {
  api('/auth/logout', { method: 'POST' }).catch(() => {});
  lockSession();
};
$('pair').onclick = async () => {
  $('pair').disabled = true;
  try {
    const result = await api('/pair/code', { method: 'POST' });
    $('pair-code').textContent = result.code.match(/.{4}/g).join('-');
    $('pair-dialog').showModal();
  } catch (error) { showNotice(error.message); }
  finally { $('pair').disabled = false; }
};
$('copy-pair').onclick = () => copyCode($('pair-code').textContent, $('copy-pair'));
$('pair-dialog').onclose = () => { $('pair-code').textContent = ''; };
$('settings').onclick = () => $('admin-dialog').showModal();
$('admin-dialog').onclose = () => {
  $('app-password').value = ''; $('guest').value = '';
  errorText('manual-code'); errorText('admin-notice');
};
$('sender-form').onsubmit = async event => {
  event.preventDefault();
  const password = $('app-password').value;
  $('app-password').value = '';
  $('save-sender').disabled = true;
  errorText('admin-notice', 'Verificando la conexión con Gmail…');
  try {
    await api('/admin/sender', { method: 'PUT', body: { password } });
    $('manual-form').hidden = true;
    errorText('admin-notice', 'Remitente verificado. El acceso por correo ya está activo.');
  } catch (error) { errorText('admin-notice', error.message); }
  finally { $('save-sender').disabled = false; }
};
$('manual-form').onsubmit = async event => {
  event.preventDefault();
  errorText('manual-code'); errorText('admin-notice');
  try {
    const { code } = await api('/admin/code', { method: 'POST', body: { email: $('guest').value.trim() } });
    errorText('manual-code', code);
  } catch (error) { errorText('admin-notice', error.message); }
};
$('new-chat').addEventListener('click', newChat);
$('menu').addEventListener('click', () => { const open = $('sidebar').classList.toggle('open'); $('menu').setAttribute('aria-expanded', String(open)); });
$('composer').addEventListener('submit', event => { event.preventDefault(); sendMessage(); });
$('prompt').addEventListener('keydown', event => { if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) { event.preventDefault(); $('composer').requestSubmit(); } });
$('retry').addEventListener('click', () => sendMessage(true));
updateControls(); renderMessages(); initialize();
setInterval(() => { if (!document.hidden && ($('monitor-dialog').open || $('catalog-dialog').open || state.busy)) pollNodes(); }, 2000);
setInterval(() => { if (!document.hidden && !$('monitor-dialog').open && !$('catalog-dialog').open && !state.busy) pollNodes(); }, 5000);
document.addEventListener('visibilitychange', () => { if (!document.hidden) pollNodes(); });
// Retry initialization after a startup network failure, but never bypass the token dialog.
setInterval(() => { if (!state.authenticated && !$('auth-dialog').open && !state.busy) initialize(); }, 5000);
