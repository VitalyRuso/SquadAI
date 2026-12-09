# 🌍 Localization & Language Policy

**Principle:** *English-First Internals, Multilingual by Design.*

SquadAI separates internal engineering operations from user-facing localization. All codebase artifacts, system prompts, telemetry, and API contracts remain strictly **English**, while the user interface natively supports **English (`en`)**, **Spanish (`es`)**, and **Russian (`ru`)**, and AI agents dynamically adapt their replies to each user's language.

---

## 1. System Language Matrix

| Layer / Component | Language Policy | Enforcement |
| :--- | :--- | :--- |
| **Repository & Documentation** | `English (en)` | Mandatory across `README.md`, `docs/`, issues, PRs, and commit messages. |
| **Source Code & Comments** | `English (en)` | Mandatory across all Python, JavaScript, SQL, YAML, and shell scripts. |
| **Logs, Errors & API Codes** | `English (en)` | Backend emits canonical English status codes (e.g., `WAITING_FOR_GPU`), never translated UI prose. |
| **Agent System Prompts & MCP** | `English (en)` | All base prompts (`agents/prompts/*.en.md`) and MCP tool schemas are written in English. |
| **Web & PWA Interface** | `en` · `es` · `ru` | Driven by client-side locale dictionaries in `web/locales/`. |
| **Agent Responses** | `Auto-Detect` | Matches the user's prompt language (or explicit user preference) without translating original source citations. |
| **User Files & Legal Sources** | `Preserve Original` | Uploaded files and Spanish statutory texts (BOE, CENDOJ, EUR-Lex) remain in their original language during RAG and analysis. |

---

## 2. English-First Engineering Rules

### 2.1 Backend APIs Emit Status Codes, Not UI Strings
The Raspberry Pi gateway and GPU workers must never hardcode user-facing display messages. API responses return structured machine-readable event codes and parameters that the frontend resolves against the active locale file:

```json
{
  "job_id": "job_8f92a1",
  "state": "WAITING_FOR_GPU",
  "meta": {
    "queue_position": 2,
    "active_gaming_nodes": 2,
    "estimated_wait_sec": 45
  }
}
```

### 2.2 Agent Prompt Language Directive
Every system prompt in `agents/prompts/*.en.md` is authored in English for maximum reasoning accuracy across local LLMs and includes a standardized output directive:

```markdown
## Output Language Policy
- Respond in the exact language used in the user's latest message unless the user explicitly requests a different output language.
- Keep technical identifiers, code snippets, and official legal citations (e.g., Spanish BOE articles or court rulings) in their original authoritative form.
```

### 2.3 No Blind Pre-Translation of User Inputs
User prompts, uploaded documents, and legal case descriptions must **not** be automatically translated into English before inference. Translating Spanish legal terminology (*despido improcedente*, *recurso de reposición*) into English introduces semantic drift and degrades citation accuracy.

---

## 3. UI Localization Architecture (`web/`)

### 3.1 Directory Layout

```text
SquadAI/
├── web/
│   ├── locales/
│   │   ├── en.json          # Canonical source of truth (English)
│   │   ├── es.json          # Spanish translation (Español)
│   │   └── ru.json          # Russian translation (Русский)
│   └── js/
│       └── i18n.js          # Locale loader, fallback resolver, and DOM binder
├── agents/
│   └── prompts/
│       ├── general.en.md
│       ├── legal.en.md
│       ├── math.en.md
│       └── coding.en.md
└── tests/
    └── test_localization.py # Automated key-parity and placeholder validation
```

### 3.2 Key Naming Conventions
* `en.json` is the **canonical schema**. No key may exist in `es.json` or `ru.json` without first being defined in `en.json`.
* Use lowercase `snake_case` organized into hierarchical namespaces:
  * `app.*` — Global titles, subtitles, and navigation.
  * `cluster.*` — Node hardware statuses (`online`, `in_game`, `waking`, `sleeping`, `offline`).
  * `queue.*` — Job lifecycle states and load notices.
  * `agents.*` — Agent names and short descriptions.
  * `search.*` — Standard vs. Private (Tor MCP) search toggles and disclaimers.
  * `settings.*` — Language selectors and owner GPU controls.
  * `errors.*` — User-friendly error explanations mapped from backend error codes.

### 3.3 Locale File Structure (`en.json` / `es.json` / `ru.json`)

#### `web/locales/en.json`
```json
{
  "app": {
    "title": "SquadAI",
    "tagline": "One assistant. A whole squad behind it.",
    "new_chat": "New Chat",
    "input_placeholder": "Ask anything or attach a file..."
  },
  "cluster": {
    "status_online": "Online",
    "status_in_game": "In Game",
    "status_waking": "Waking Node",
    "status_sleeping": "Sleeping",
    "status_offline": "Offline",
    "summary": "{available} of {total} GPUs available"
  },
  "queue": {
    "WAITING_FOR_GPU": "Queued (position #{position}). Waiting for an available GPU — {gaming} nodes are currently in game.",
    "WAKING_NODE": "Waking {node} via Wake-on-LAN. This usually takes 15–30 seconds...",
    "LOADING_MODEL": "Loading {model} on {node}...",
    "RUNNING": "Generating response on {node}..."
  },
  "agents": {
    "auto": "Auto",
    "general": "General Assistant",
    "legal_pro": "Legal Pro",
    "math_pro": "Math Pro",
    "developer_studio": "Developer Studio",
    "image_studio": "Image Studio"
  },
  "search": {
    "mode_auto": "Auto Search",
    "mode_web": "Web Search",
    "mode_private": "Private Search (Tor)",
    "tor_notice": "Routed through isolated Tor MCP. Never falls back to standard search if Tor is unavailable."
  }
}
```

#### `web/locales/es.json`
```json
{
  "app": {
    "title": "SquadAI",
    "tagline": "Un asistente. Todo un escuadrón detrás.",
    "new_chat": "Nuevo chat",
    "input_placeholder": "Pregunta lo que quieras o adjunta un archivo..."
  },
  "cluster": {
    "status_online": "En línea",
    "status_in_game": "En juego",
    "status_waking": "Encendiendo nodo",
    "status_sleeping": "En reposo",
    "status_offline": "Desconectado",
    "summary": "{available} de {total} GPUs disponibles"
  },
  "queue": {
    "WAITING_FOR_GPU": "En cola (posición #{position}). Esperando una GPU libre — {gaming} nodos están en juego ahora mismo.",
    "WAKING_NODE": "Despertando {node} mediante Wake-on-LAN. Suele tardar entre 15 y 30 segundos...",
    "LOADING_MODEL": "Cargando {model} en {node}...",
    "RUNNING": "Generando respuesta en {node}..."
  },
  "agents": {
    "auto": "Automático",
    "general": "Asistente General",
    "legal_pro": "Legal Pro",
    "math_pro": "Math Pro",
    "developer_studio": "Estudio de Desarrollo",
    "image_studio": "Estudio de Imagen"
  },
  "search": {
    "mode_auto": "Búsqueda automática",
    "mode_web": "Búsqueda web",
    "mode_private": "Búsqueda privada (Tor)",
    "tor_notice": "Enrutado mediante Tor MCP aislado. Nunca cambia a búsqueda normal si Tor no está disponible."
  }
}
```

#### `web/locales/ru.json`
```json
{
  "app": {
    "title": "SquadAI",
    "tagline": "Один ассистент. Целый отряд за спиной.",
    "new_chat": "Новый чат",
    "input_placeholder": "Спросите что угодно или прикрепите файл..."
  },
  "cluster": {
    "status_online": "Онлайн",
    "status_in_game": "В игре",
    "status_waking": "Пробуждение узла",
    "status_sleeping": "Спит",
    "status_offline": "Офлайн",
    "summary": "Доступно GPU: {available} из {total}"
  },
  "queue": {
    "WAITING_FOR_GPU": "В очереди (позиция #{position}). Ожидание свободной GPU — сейчас в игре узлов: {gaming}.",
    "WAKING_NODE": "Пробуждаем {node} через Wake-on-LAN. Обычно это занимает 15–30 секунд...",
    "LOADING_MODEL": "Загрузка {model} на {node}...",
    "RUNNING": "Генерация ответа на {node}..."
  },
  "agents": {
    "auto": "Авто",
    "general": "Общий ассистент",
    "legal_pro": "Legal Pro",
    "math_pro": "Math Pro",
    "developer_studio": "Студия разработки",
    "image_studio": "Студия изображений"
  },
  "search": {
    "mode_auto": "Автопоиск",
    "mode_web": "Поиск в сети",
    "mode_private": "Приватный поиск (Tor)",
    "tor_notice": "Маршрутизация через изолированный Tor MCP. При недоступности Tor запрос останавливается без перехода в обычную сеть."
  }
}
```

---

## 4. Interpolation, Fallback & User Settings

### 4.1 Variable Interpolation
* Dynamic placeholders use single curly braces: `{node}`, `{model}`, `{position}`, `{available}`, `{total}`.
* Translators may reorder placeholders to fit target grammar (e.g., Spanish or Russian word order), but placeholder names must remain identical to `en.json`.

### 4.2 Fallback Resolution Order
When `web/js/i18n.js` resolves a key `k` for active locale `L`:
1. Look up `k` in `locales/{L}.json`.
2. If missing or empty, fall back to `locales/en.json`.
3. If still missing, render the raw key string `k` and log a warning in the browser console.

### 4.3 User Language Preferences
Each user account stores two independent settings in SQLite:
* `ui_locale`: `"auto"` | `"en"` | `"es"` | `"ru"` (defaults to `"auto"`, inferred from `navigator.language` on first visit).
* `response_language`: `"auto"` | `"en"` | `"es"` | `"ru"` (defaults to `"auto"`, matching the user's message language).

---

## 5. Verification & Acceptance Criteria (`v0.1+`)

Before merging any PR that touches UI strings or backend status codes, `tests/test_localization.py` must verify:

1. **Valid JSON Syntax:** `en.json`, `es.json`, and `ru.json` parse cleanly as UTF-8 JSON.
2. **100% Key Parity:** The flattened key sets of `es.json` and `ru.json` match `en.json` with zero missing or orphaned keys.
3. **Placeholder Integrity:** Every `{variable}` token in `en.json` appears with the exact same name in `es.json` and `ru.json`.
4. **No Empty Strings:** No translation value is empty or whitespace-only.
5. **Backend English-Only Codes:** All job state and error enums in `gateway/` contain strictly ASCII English identifiers.
