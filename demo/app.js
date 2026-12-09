'use strict';
const $ = id => document.getElementById(id);
const agents = ['auto','general','legal','math','code','image','documents','research'];
const gpuNames = ['RX 9070 XT','RTX 5070 Ti','RX 6950 XT','GTX 1650'];
let locale = 'en', labels = {}, selected = 'auto';
let generation = 0;
function text(key) { return labels[key] ?? key; }
function makeButton(key, card) {
  const button = document.createElement('button');
  button.type = 'button'; button.className = card ? 'card' : 'agent';
  button.textContent = text(key); button.setAttribute('aria-pressed', String(selected === key));
  if (card) { const small = document.createElement('small'); small.textContent = text(key + '_desc'); button.append(small); }
  button.addEventListener('click', () => { selected = key; renderAgents(); });
  return button;
}
function renderAgents() {
  $('agents').replaceChildren(...agents.map(key => makeButton(key, false)));
  $('cards').replaceChildren(...agents.map(key => makeButton(key, true)));
  $('selected').textContent = text('selected') + ': ' + text(selected);
}
function renderStatus() {
  const state = $('scenario').value;
  $('status').textContent = text(state + '_msg');
  $('nodes').replaceChildren(...gpuNames.map(name => { const node = document.createElement('div'); node.className = 'node'; node.textContent = name; const small = document.createElement('small'); small.textContent = text(state); node.append(small); return node; }));
}
async function changeLanguage(lang) {
  const request = ++generation;
  try {
    const response = await fetch('locales/' + lang + '.json');
    if (!response.ok) throw new Error('Locale unavailable');
    const data = await response.json();
    if (request !== generation) return;
    locale = lang; labels = data; document.documentElement.lang = lang;
    $('language').value = lang;
    document.querySelectorAll('[data-i18n]').forEach(el => { el.textContent = text(el.dataset.i18n); });
    document.querySelectorAll('[data-placeholder]').forEach(el => { el.placeholder = text(el.dataset.placeholder); });
    renderAgents(); renderStatus();
    try { localStorage.setItem('squadai-demo-locale', lang); } catch (_) { /* Optional persistence. */ }
  } catch (error) { if (request === generation) $('status').textContent = 'Unable to load locale. Serve this directory over HTTP.'; }
}
$('language').addEventListener('change', event => changeLanguage(event.target.value));
$('scenario').addEventListener('change', renderStatus);
$('composer').addEventListener('submit', event => {
  event.preventDefault(); const input = $('message').value.trim(); if (!input) return;
  const user = document.createElement('div'); user.className = 'message'; user.textContent = input;
  const result = document.createElement('div'); result.className = 'message'; result.textContent = text(selected) + ': ' + text($('scenario').value + '_msg') + '\n' + text('simulated');
  $('feed').append(user, result); $('message').value = '';
});
let saved; try { saved = localStorage.getItem('squadai-demo-locale'); } catch (_) { /* Optional persistence. */ }
const browserLocale = navigator.language.split('-')[0];
changeLanguage(['en','es','ru'].includes(saved) ? saved : ['en','es','ru'].includes(browserLocale) ? browserLocale : 'en');
