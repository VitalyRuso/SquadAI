/**
 * SquadAI Main UI Controller
 */

import { CONFIG, UPLOAD_CONFIG, AGENTS } from "./config.js";
import { i18n } from "./i18n.js";
import { api } from "./api.js";

const EXTRA_STRINGS = {
  en: {
    "chat.back_home": "Back to tools",
    "chat.menu_verify": "Send for verification",
    "chat.menu_share": "Share chat",
    "chat.menu_pin": "Pin chat",
    "chat.menu_unpin": "Unpin chat",
    "chat.menu_rename": "Rename",
    "chat.menu_delete": "Delete chat",
    "chat.toast_shared": "Chat copied to clipboard",
    "chat.toast_deleted": "Chat deleted",
    "chat.toast_verifying": "Sent to DEEP node for verification...",
    "chat.verify_prompt": "Verify all claims, legal citations, and calculations in the previous response.",
    "composer.ai_control_off": "Give AI Control",
    "composer.ai_control_on": "AI Control: ON",
    "composer.ai_control_tag": "AI Control",
    "composer.ai_control_banner": "🤖 AI has PC control (screen, mouse, commands)",
    "composer.ai_control_perms": "Permissions",
    "composer.ai_control_stop": "Stop"
  },
  es: {
    "chat.back_home": "Volver a herramientas",
    "chat.menu_verify": "Enviar a verificación",
    "chat.menu_share": "Compartir chat",
    "chat.menu_pin": "Fijar chat",
    "chat.menu_unpin": "Desfijar chat",
    "chat.menu_rename": "Renombrar",
    "chat.menu_delete": "Eliminar chat",
    "chat.toast_shared": "Chat copiado al portapapeles",
    "chat.toast_deleted": "Chat eliminado",
    "chat.toast_verifying": "Enviado al nodo DEEP para verificación...",
    "chat.verify_prompt": "Verifica todos los datos, citas legales y cálculos de la respuesta anterior.",
    "composer.ai_control_off": "Dar control a la IA",
    "composer.ai_control_on": "Control IA: ACTIVO",
    "composer.ai_control_tag": "Control IA",
    "composer.ai_control_banner": "🤖 La IA tiene control del PC (pantalla, ratón, comandos)",
    "composer.ai_control_perms": "Permisos",
    "composer.ai_control_stop": "Desactivar"
  },
  ru: {
    "chat.back_home": "Вернуться к инструментам",
    "chat.menu_verify": "Отправить на проверку",
    "chat.menu_share": "Поделиться чатом",
    "chat.menu_pin": "Закрепить чат",
    "chat.menu_unpin": "Открепить чат",
    "chat.menu_rename": "Переименовать",
    "chat.menu_delete": "Удалить чат",
    "chat.toast_shared": "Чат скопирован в буфер обмена",
    "chat.toast_deleted": "Чат удалён",
    "chat.toast_verifying": "Отправлено на глубокую проверку...",
    "chat.verify_prompt": "Проверь все факты, ссылки на законы и расчёты из предыдущего ответа.",
    "composer.ai_control_off": "Дать ИИ контроль",
    "composer.ai_control_on": "ИИ-контроль: ВКЛ",
    "composer.ai_control_tag": "ИИ-контроль",
    "composer.ai_control_banner": "🤖 ИИ получил контроль над ПК (экран, мышь, команды)",
    "composer.ai_control_perms": "Права",
    "composer.ai_control_stop": "Отключить"
  }
};

function tr(key, vars = {}) {
  const val = i18n.t(key, vars);
  if (val === key) {
    return EXTRA_STRINGS[i18n.locale]?.[key] || EXTRA_STRINGS.en?.[key] || key;
  }
  return val;
}

const state = {
  chats: [],
  activeChatId: null,
  openMenuChatId: null,
  renamingChatId: null,
  selectedAgent: "auto",
  searchMode: "auto", // auto | web | tor
  pcAccess: false,
  pcPermissions: {
    screen: true,
    terminal: true,
    files: true
  },
  incognito: false,
  attachments: [],
  nodes: []
};

const $ = (id) => document.getElementById(id);

async function bootstrap() {
  await i18n.init();
  setupFileInputs();
  ensureChatContextMenu();
  bindEvents();
  applyTranslations();
  await refreshCluster();
  renderAgentGrid();
  renderStarterChips();
  renderChatList();
  setInterval(refreshCluster, CONFIG.POLL_NODES_INTERVAL_MS);
}

function setupFileInputs() {
  $("fileInputPhoto").accept = UPLOAD_CONFIG.categories.image.accept;
  $("fileInputDoc").accept = UPLOAD_CONFIG.categories.document.accept;
  $("fileInputCode").accept = UPLOAD_CONFIG.categories.code.accept;
}

function ensureChatContextMenu() {
  if ($("chatContextMenu")) return;
  const menu = document.createElement("div");
  menu.id = "chatContextMenu";
  menu.className = "chat-context-menu hidden";
  document.body.appendChild(menu);
}

function closeChatContextMenu() {
  const menu = $("chatContextMenu");
  if (menu) menu.classList.add("hidden");
  if (state.openMenuChatId !== null) {
    state.openMenuChatId = null;
    renderChatList();
  }
}

function openChatContextMenu(chat, anchorBtn) {
  const menu = $("chatContextMenu");
  if (!menu) return;

  if (state.openMenuChatId === chat.id && !menu.classList.contains("hidden")) {
    closeChatContextMenu();
    return;
  }

  state.openMenuChatId = chat.id;
  renderChatList();

  menu.innerHTML = `
    <button class="chat-context-item" data-action="verify">
      <span>✅</span>
      <span>${tr("chat.menu_verify")}</span>
    </button>
    <button class="chat-context-item" data-action="share">
      <span>🔗</span>
      <span>${tr("chat.menu_share")}</span>
    </button>
    <button class="chat-context-item" data-action="pin">
      <span>📌</span>
      <span>${tr(chat.pinned ? "chat.menu_unpin" : "chat.menu_pin")}</span>
    </button>
    <button class="chat-context-item" data-action="rename">
      <span>✏️</span>
      <span>${tr("chat.menu_rename")}</span>
    </button>
    <div class="popover-divider"></div>
    <button class="chat-context-item danger" data-action="delete">
      <span>🗑️</span>
      <span>${tr("chat.menu_delete")}</span>
    </button>
  `;

  menu.querySelectorAll("[data-action]").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      const action = btn.dataset.action;
      closeChatContextMenu();
      handleChatMenuAction(action, chat.id);
    });
  });

  menu.classList.remove("hidden");

  const rect = anchorBtn.getBoundingClientRect();
  const menuWidth = 215;
  const menuHeight = menu.offsetHeight || 205;

  let left = rect.right + 6;
  if (left + menuWidth > window.innerWidth - 10) {
    left = Math.max(10, rect.left - menuWidth - 6);
  }

  let top = rect.top;
  if (top + menuHeight > window.innerHeight - 10) {
    top = Math.max(10, window.innerHeight - menuHeight - 10);
  }

  menu.style.left = `${left}px`;
  menu.style.top = `${top}px`;
}

async function handleChatMenuAction(action, chatId) {
  const chat = state.chats.find((c) => c.id === chatId);
  if (!chat) return;

  if (action === "delete") {
    state.chats = state.chats.filter((c) => c.id !== chatId);
    if (state.activeChatId === chatId) {
      resetToWelcome();
    } else {
      renderChatList();
    }
    showToast(tr("chat.toast_deleted"));
    return;
  }

  if (action === "pin") {
    chat.pinned = !chat.pinned;
    renderChatList();
    return;
  }

  if (action === "rename") {
    state.renamingChatId = chatId;
    renderChatList();
    return;
  }

  if (action === "share") {
    const header = `SquadAI · ${chat.title}\n${"—".repeat(28)}\n`;
    const body = chat.messages
      .map((m) => `${m.role === "user" ? "You" : "SquadAI"}:\n${m.content}`)
      .join("\n\n");
    const shareText = header + body;

    try {
      await navigator.clipboard.writeText(shareText);
      showToast(tr("chat.toast_shared"));
    } catch {
      const ta = document.createElement("textarea");
      ta.value = shareText;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      ta.remove();
      showToast(tr("chat.toast_shared"));
    }
    return;
  }

  if (action === "verify") {
    openSavedChat(chatId);
    closeMobileSidebar();
    showToast(tr("chat.toast_verifying"));

    const verifyPrompt = tr("chat.verify_prompt");
    const lastAssistant = [...chat.messages].reverse().find((m) => m.role === "assistant");
    const contextSnippet = lastAssistant ? `\n\nTarget response:\n"${lastAssistant.content.slice(0, 320)}"` : "";

    appendMessageBubble({
      role: "user",
      content: `✅ ${verifyPrompt}`
    });

    const reply = await api.sendMessage({
      chatId: chat.id,
      text: verifyPrompt + contextSnippet,
      agent: chat.agent === "auto" ? "math_pro" : chat.agent,
      searchMode: "web",
      pcAccess: false,
      pcPermissions: state.pcPermissions,
      attachments: [],
      locale: i18n.locale
    });

    reply.verified = true;
    chat.verified = true;
    chat.messages.push({ role: "user", content: `✅ ${verifyPrompt}` }, reply);
    appendMessageBubble(reply);
    renderChatList();
  }
}

function openSavedChat(chatId) {
  const c = state.chats.find((item) => item.id === chatId);
  if (!c) return;

  state.activeChatId = c.id;
  state.selectedAgent = c.agent;
  state.pcAccess = Boolean(c.pcAccess);

  $("welcomeScreen").classList.add("hidden");
  $("emptyChatState").classList.add("hidden");
  $("messageFeed").classList.remove("hidden");
  $("activeChatBar").classList.remove("hidden");
  $("messageFeed").innerHTML = "";
  c.messages.forEach(appendMessageBubble);

  updateAgentLabels();
  updatePcButtons();
  renderChatList();
}

function applyTranslations() {
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    el.textContent = tr(el.dataset.i18n);
  });
  document.querySelectorAll("[data-i18n-placeholder]").forEach((el) => {
    el.placeholder = tr(el.dataset.i18nPlaceholder);
  });
  document.querySelectorAll(".lang-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.lang === i18n.locale);
  });
  updateAgentLabels();
  updatePcButtons();
  updateSearchPill();
  renderAgentGrid();
  renderStarterChips();
  updateClusterBanner();
}

function renderAgentGrid() {
  const grid = $("agentGrid");
  grid.innerHTML = "";
  AGENTS.forEach((ag) => {
    const card = document.createElement("button");
    card.className = "agent-card";
    card.innerHTML = `
      <span class="agent-card-icon">${ag.icon}</span>
      <div class="agent-card-title">${tr(`agents.${ag.id}.name`)}</div>
      <div class="agent-card-sub">${tr(`agents.${ag.id}.sub`)}</div>
    `;
    card.addEventListener("click", () => startNewChatWithAgent(ag.id));
    grid.appendChild(card);
  });
}

function startNewChatWithAgent(agentId) {
  state.selectedAgent = agentId;
  state.activeChatId = null;
  state.attachments = [];
  renderAttachments();

  if (agentId === "developer_studio") {
    state.pcAccess = true;
  }

  $("welcomeScreen").classList.add("hidden");
  $("messageFeed").classList.add("hidden");
  $("emptyChatState").classList.remove("hidden");
  $("activeChatBar").classList.remove("hidden");
  $("messageFeed").innerHTML = "";

  updateAgentLabels();
  updatePcButtons();
  renderStarterChips();
  renderChatList();
  $("promptInput").focus();
}

function resetToWelcome() {
  state.activeChatId = null;
  state.selectedAgent = "auto";
  state.attachments = [];
  renderAttachments();
  $("welcomeScreen").classList.remove("hidden");
  $("emptyChatState").classList.add("hidden");
  $("messageFeed").classList.add("hidden");
  $("activeChatBar").classList.add("hidden");
  updateAgentLabels();
  renderStarterChips();
  renderChatList();
}

function updateAgentLabels() {
  const ag = AGENTS.find((a) => a.id === state.selectedAgent) || AGENTS[0];
  const label = tr(`agents.${ag.id}.name`);
  const sub = tr(`agents.${ag.id}.sub`);

  $("composerAgentIcon").textContent = ag.icon;
  $("composerAgentLabel").textContent = label;
  $("activeAgentIcon").textContent = ag.icon;
  $("activeAgentName").textContent = label;

  $("emptyAgentIcon").textContent = ag.icon;
  $("emptyAgentTitle").textContent = label;
  $("emptyAgentSub").textContent = sub;
}

function updatePcButtons() {
  $("headerPcBtn").classList.toggle("active", state.pcAccess);
  $("composerPcBtn").classList.toggle("active-pc", state.pcAccess);
  $("composerPcLabel").textContent = tr(
    state.pcAccess ? "composer.ai_control_on" : "composer.ai_control_off"
  );
  $("activePcTag").classList.toggle("hidden", !state.pcAccess);
  $("aiControlBanner").classList.toggle("hidden", !state.pcAccess);
  $("pcAccessCheckbox").checked = state.pcAccess;

  const activeChat = state.chats.find((c) => c.id === state.activeChatId);
  if (activeChat) {
    activeChat.pcAccess = state.pcAccess;
    renderChatList();
  }
}

function updateSearchPill() {
  const map = {
    auto: { icon: "🌐", key: "composer.search_auto" },
    web: { icon: "🔎", key: "composer.search_web" },
    tor: { icon: "🧅", key: "composer.search_tor" }
  };
  const cfg = map[state.searchMode];
  $("searchModeIcon").textContent = cfg.icon;
  $("searchModeLabel").textContent = tr(cfg.key);
  $("searchModeBtn").classList.toggle("active-tor", state.searchMode === "tor");
  $("torNoticeBanner").classList.toggle("hidden", state.searchMode !== "tor");
}

function renderStarterChips() {
  const wrap = $("starterChips");
  wrap.innerHTML = "";
  const list = i18n.t(`starters.${state.selectedAgent}`);
  if (!Array.isArray(list)) return;

  list.forEach((text) => {
    const btn = document.createElement("button");
    btn.className = "starter-chip";
    btn.textContent = text;
    btn.addEventListener("click", () => {
      $("promptInput").value = text;
      sendCurrentMessage();
    });
    wrap.appendChild(btn);
  });
}

function handleFilesSelected(fileList, categoryKey) {
  const cat = UPLOAD_CONFIG.categories[categoryKey];
  Array.from(fileList).forEach((file) => {
    if (state.attachments.length >= UPLOAD_CONFIG.maxFilesPerMessage) return;
    const sizeMB = file.size / (1024 * 1024);
    if (sizeMB > UPLOAD_CONFIG.maxFileSizeMB) {
      showToast(tr("composer.file_too_large", { max: UPLOAD_CONFIG.maxFileSizeMB }));
      return;
    }
    const ext = file.name.split(".").pop().toLowerCase();
    if (!cat.extensions.includes(ext)) {
      showToast(tr("composer.unsupported_format", { ext }));
      return;
    }
    state.attachments.push({ name: file.name, icon: cat.icon, file });
    if (state.selectedAgent === "auto" && cat.suggestedAgent) {
      state.selectedAgent = cat.suggestedAgent;
      updateAgentLabels();
    }
  });
  renderAttachments();
}

function renderAttachments() {
  const strip = $("attachmentStrip");
  strip.innerHTML = "";
  strip.classList.toggle("hidden", state.attachments.length === 0);
  state.attachments.forEach((att, idx) => {
    const chip = document.createElement("div");
    chip.className = "att-chip";
    chip.innerHTML = `<span>${att.icon}</span><span>${att.name}</span><button data-idx="${idx}">✕</button>`;
    chip.querySelector("button").addEventListener("click", () => {
      state.attachments.splice(idx, 1);
      renderAttachments();
    });
    strip.appendChild(chip);
  });
}

async function sendCurrentMessage() {
  const input = $("promptInput");
  const text = input.value.trim();
  if (!text && state.attachments.length === 0) return;

  $("welcomeScreen").classList.add("hidden");
  $("emptyChatState").classList.add("hidden");
  $("messageFeed").classList.remove("hidden");
  $("activeChatBar").classList.remove("hidden");

  const currentAttachments = [...state.attachments];
  const fallbackTitle =
    text.slice(0, 34) ||
    currentAttachments[0]?.name ||
    tr(`agents.${state.selectedAgent}.name`);

  let chat = state.chats.find((c) => c.id === state.activeChatId);

  if (!state.activeChatId) {
    chat = {
      id: `chat_${Date.now()}`,
      agent: state.selectedAgent,
      pcAccess: state.pcAccess,
      pinned: false,
      verified: false,
      title: fallbackTitle,
      messages: []
    };
    state.activeChatId = chat.id;
    if (!state.incognito) {
      state.chats.unshift(chat);
    }
    renderChatList();
  } else if (chat && chat.messages.length === 0) {
    chat.title = fallbackTitle;
    renderChatList();
  }

  appendMessageBubble({
    role: "user",
    content: text || `[${currentAttachments.map((a) => a.name).join(", ")}]`
  });

  input.value = "";
  state.attachments = [];
  renderAttachments();

  const reply = await api.sendMessage({
    chatId: state.activeChatId,
    text,
    agent: state.selectedAgent,
    searchMode: state.searchMode,
    pcAccess: state.pcAccess,
    pcPermissions: state.pcPermissions,
    attachments: currentAttachments,
    locale: i18n.locale
  });

  if (chat) {
    if (reply.verified) chat.verified = true;
    chat.messages.push({ role: "user", content: text }, reply);
    renderChatList();
  }
  appendMessageBubble(reply);
}

function appendMessageBubble(msg) {
  const feed = $("messageFeed");
  const div = document.createElement("div");
  div.className = `msg msg-${msg.role}`;

  if (msg.role === "assistant") {
    const verifiedTag = msg.verified ? ` · ✅ ${tr("chat.verified_badge")}` : "";
    div.innerHTML = `
      <div class="msg-meta">⚡ ${msg.node_name || "SquadAI"}${verifiedTag}</div>
      <div>${msg.content}</div>
    `;
  } else {
    div.textContent = msg.content;
  }

  feed.appendChild(div);
  $("viewport").scrollTop = $("viewport").scrollHeight;
}

function renderChatList() {
  const list = $("chatList");
  list.innerHTML = "";
  if (state.chats.length === 0) {
    list.innerHTML = `<div class="muted" style="padding:12px;text-align:center;">${tr("chat.empty_history")}</div>`;
    return;
  }

  const ordered = [
    ...state.chats.filter((c) => c.pinned),
    ...state.chats.filter((c) => !c.pinned)
  ];

  ordered.forEach((c) => {
    const ag = AGENTS.find((a) => a.id === c.agent) || AGENTS[0];
    const isMenuOpen = state.openMenuChatId === c.id;
    const isRenaming = state.renamingChatId === c.id;

    const row = document.createElement("div");
    row.className = `chat-item ${c.id === state.activeChatId ? "active" : ""} ${isMenuOpen ? "menu-open" : ""}`;

    if (isRenaming) {
      const renameInput = document.createElement("input");
      renameInput.type = "text";
      renameInput.className = "chat-rename-input";
      renameInput.value = c.title;

      const finishRename = (save) => {
        if (save) {
          const nextTitle = renameInput.value.trim();
          if (nextTitle) c.title = nextTitle;
        }
        state.renamingChatId = null;
        renderChatList();
      };

      renameInput.addEventListener("click", (e) => e.stopPropagation());
      renameInput.addEventListener("keydown", (e) => {
        if (e.key === "Enter") {
          e.preventDefault();
          finishRename(true);
        } else if (e.key === "Escape") {
          finishRename(false);
        }
      });
      renameInput.addEventListener("blur", () => finishRename(true));

      row.appendChild(renameInput);
      list.appendChild(row);
      setTimeout(() => {
        renameInput.focus();
        renameInput.select();
      }, 0);
      return;
    }

    const titleWrap = document.createElement("div");
    titleWrap.className = "chat-item-title";
    const badges = `${c.pinned ? "📌" : ""}${c.verified ? "✅" : ""}${c.pcAccess ? "🤖" : ""}`;
    titleWrap.innerHTML = `
      <span>${ag.icon}</span>
      <span class="chat-item-text">${c.title}</span>
      ${badges ? `<span class="chat-item-badges">${badges}</span>` : ""}
    `;

    const moreBtn = document.createElement("button");
    moreBtn.className = "chat-more-btn";
    moreBtn.type = "button";
    moreBtn.setAttribute("aria-label", "Chat options");
    moreBtn.textContent = "⋮";
    moreBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      openChatContextMenu(c, moreBtn);
    });

    row.appendChild(titleWrap);
    row.appendChild(moreBtn);

    row.addEventListener("click", () => {
      closeChatContextMenu();
      openSavedChat(c.id);
      closeMobileSidebar();
    });

    list.appendChild(row);
  });
}

async function refreshCluster() {
  state.nodes = await api.getNodes();
  const avail = state.nodes.filter((n) => n.status === "online").length;
  $("clusterPillText").textContent = tr("cluster.pill", {
    available: avail,
    total: state.nodes.length
  });
  $("clusterDot").className = `dot ${avail > 0 ? "dot-online" : "dot-in_game"}`;
  updateClusterBanner();
  renderNodeModalList();
}

function updateClusterBanner() {
  const banner = $("queueBanner");
  const heavyOnline = state.nodes.some((n) => n.tier === "DEEP" && n.status === "online");
  const anySleeping = state.nodes.some((n) => n.status === "sleeping");

  if (heavyOnline) {
    banner.classList.add("hidden");
    return;
  }
  banner.classList.remove("hidden");
  $("queueBannerText").textContent = tr(
    anySleeping ? "cluster.queue_banner_sleeping" : "cluster.queue_banner_gaming"
  );
  $("bannerWakeBtn").classList.toggle("hidden", !anySleeping);
}

function renderNodeModalList() {
  const list = $("nodeList");
  list.innerHTML = "";
  state.nodes.forEach((node) => {
    const row = document.createElement("div");
    row.className = "node-row";
    const statusLabel = tr(`cluster.status_${node.status}`);
    row.innerHTML = `
      <div>
        <strong>${node.name}</strong> <span class="muted">(${node.vram})</span>
        <div class="muted">${node.owner} · <span class="dot dot-${node.status}"></span> ${statusLabel}</div>
      </div>
      <div style="display:flex;gap:6px;">
        ${
          node.status === "sleeping"
            ? `<button class="btn-mini" data-wake="${node.node_id}">${tr("cluster.wake_btn")}</button>`
            : `<button class="btn-mini" data-toggle="${node.node_id}">${
                node.status === "online" ? "In Game" : "Online"
              }</button>`
        }
      </div>
    `;
    const wakeBtn = row.querySelector("[data-wake]");
    if (wakeBtn) {
      wakeBtn.addEventListener("click", async () => {
        await api.wakeNode(node.node_id);
        await refreshCluster();
      });
    }
    const togBtn = row.querySelector("[data-toggle]");
    if (togBtn) {
      togBtn.addEventListener("click", async () => {
        const next = node.status === "online" ? "in_game" : "online";
        await api.setNodeStatus(node.node_id, next);
        await refreshCluster();
      });
    }
    list.appendChild(row);
  });
}

function openAgentPicker() {
  const list = $("agentPickerList");
  list.innerHTML = "";
  AGENTS.forEach((ag) => {
    const row = document.createElement("button");
    row.className = "picker-row";
    row.style.color = "var(--text)";
    row.style.cursor = "pointer";
    row.innerHTML = `
      <span>${ag.icon} <strong>${tr(`agents.${ag.id}.name`)}</strong></span>
      <span class="muted">${tr(`agents.${ag.id}.sub`)}</span>
    `;
    row.addEventListener("click", () => {
      state.selectedAgent = ag.id;
      const activeChat = state.chats.find((c) => c.id === state.activeChatId);
      if (activeChat) {
        activeChat.agent = ag.id;
        renderChatList();
      }
      updateAgentLabels();
      renderStarterChips();
      $("agentPickerModal").classList.add("hidden");
    });
    list.appendChild(row);
  });
  $("agentPickerModal").classList.remove("hidden");
}

function closeMobileSidebar() {
  $("sidebar").classList.remove("open");
  $("sidebarBackdrop").classList.add("hidden");
}

function showToast(msg) {
  const t = $("toast");
  t.textContent = msg;
  t.classList.remove("hidden");
  clearTimeout(t._timer);
  t._timer = setTimeout(() => t.classList.add("hidden"), 2500);
}

function bindEvents() {
  // Hamburger toggle (works on both desktop and mobile)
  $("menuToggleBtn").addEventListener("click", () => {
    closeChatContextMenu();
    if (window.innerWidth <= 768) {
      $("sidebar").classList.toggle("open");
      $("sidebarBackdrop").classList.toggle("hidden");
    } else {
      $("sidebar").classList.toggle("collapsed");
    }
  });
  $("sidebarBackdrop").addEventListener("click", closeMobileSidebar);

  // Return to tools buttons
  $("centerBackBtn").addEventListener("click", resetToWelcome);
  $("barBackBtn").addEventListener("click", resetToWelcome);
  $("newChatBtn").addEventListener("click", () => {
    closeChatContextMenu();
    resetToWelcome();
    closeMobileSidebar();
  });
  $("brandHomeBtn").addEventListener("click", resetToWelcome);

  // Close menus on outside click, scroll, or resize
  document.addEventListener("click", () => {
    $("plusMenu").classList.add("hidden");
    closeChatContextMenu();
  });
  $("chatList").addEventListener("scroll", closeChatContextMenu);
  window.addEventListener("resize", closeChatContextMenu);

  // Language buttons
  document.querySelectorAll(".lang-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      i18n.setLocale(btn.dataset.lang);
      applyTranslations();
    });
  });

  // Incognito toggle
  $("incognitoBtn").addEventListener("click", () => {
    state.incognito = !state.incognito;
    $("incognitoBtn").textContent = state.incognito ? "🔒" : "🔓";
    showToast(tr(state.incognito ? "app.incognito_on" : "app.incognito_off"));
  });

  // Plus (+) menu & uploads
  $("plusBtn").addEventListener("click", (e) => {
    e.stopPropagation();
    closeChatContextMenu();
    $("plusMenu").classList.toggle("hidden");
  });

  document.querySelectorAll("[data-upload]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const type = btn.dataset.upload;
      if (type === "image") $("fileInputPhoto").click();
      if (type === "document") $("fileInputDoc").click();
      if (type === "code") $("fileInputCode").click();
    });
  });

  $("fileInputPhoto").addEventListener("change", (e) => handleFilesSelected(e.target.files, "image"));
  $("fileInputDoc").addEventListener("change", (e) => handleFilesSelected(e.target.files, "document"));
  $("fileInputCode").addEventListener("change", (e) => handleFilesSelected(e.target.files, "code"));

  // AI PC Control toggles & permissions
  const openPcModal = () => $("pcAccessModal").classList.remove("hidden");
  $("headerPcBtn").addEventListener("click", openPcModal);
  $("openPcPermsBtn").addEventListener("click", openPcModal);

  $("composerPcBtn").addEventListener("click", () => {
    state.pcAccess = !state.pcAccess;
    updatePcButtons();
  });

  $("stopAiControlBtn").addEventListener("click", () => {
    state.pcAccess = false;
    updatePcButtons();
  });

  $("plusPcShortcut").addEventListener("click", () => {
    state.pcAccess = true;
    updatePcButtons();
  });

  $("pcAccessCheckbox").addEventListener("change", (e) => {
    state.pcAccess = e.target.checked;
    updatePcButtons();
  });

  $("permScreen").addEventListener("change", (e) => {
    state.pcPermissions.screen = e.target.checked;
  });
  $("permTerminal").addEventListener("change", (e) => {
    state.pcPermissions.terminal = e.target.checked;
  });
  $("permFiles").addEventListener("change", (e) => {
    state.pcPermissions.files = e.target.checked;
  });

  // Search mode cycle (Auto -> Web -> Tor)
  $("searchModeBtn").addEventListener("click", () => {
    const order = ["auto", "web", "tor"];
    state.searchMode = order[(order.indexOf(state.searchMode) + 1) % order.length];
    updateSearchPill();
  });

  // Agent switchers
  $("composerAgentBtn").addEventListener("click", openAgentPicker);
  $("switchAgentBtn").addEventListener("click", openAgentPicker);

  // Cluster & App modals
  $("clusterPillBtn").addEventListener("click", () => $("clusterModal").classList.remove("hidden"));
  $("openAppModalBtn").addEventListener("click", () => {
    closeMobileSidebar();
    $("getAppModal").classList.remove("hidden");
  });
  $("bannerWakeBtn").addEventListener("click", async () => {
    const sleeping = state.nodes.find((n) => n.status === "sleeping");
    if (sleeping) {
      await api.wakeNode(sleeping.node_id);
      await refreshCluster();
    }
  });

  document.querySelectorAll(".close-modal").forEach((btn) => {
    btn.addEventListener("click", () => $(btn.dataset.close).classList.add("hidden"));
  });

  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      const isMobile = btn.dataset.tab === "mobile";
      $("tabMobile").classList.toggle("hidden", !isMobile);
      $("tabDesktop").classList.toggle("hidden", isMobile);
    });
  });

  // Send message
  $("sendBtn").addEventListener("click", sendCurrentMessage);
  $("promptInput").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      sendCurrentMessage();
    }
  });
}

bootstrap();