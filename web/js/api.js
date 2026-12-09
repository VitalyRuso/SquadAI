/**
 * SquadAI Backend Adapter
 * Switches cleanly between local UI simulation and your Raspberry Pi FastAPI Gateway.
 */

import { CONFIG } from "./config.js";

const MOCK_NODES = [
  { node_id: "node-01", name: "RX 9070 XT", owner: "Vitaly", vram: "16 GB", tier: "DEEP", status: "online" },
  { node_id: "node-02", name: "RTX 5070 Ti", owner: "Friend #1", vram: "16 GB", tier: "DEEP", status: "online" },
  { node_id: "node-03", name: "RX 6950 XT", owner: "Friend #2", vram: "16 GB", tier: "SMART", status: "in_game" },
  { node_id: "node-04", name: "GTX 1650", owner: "Vitaly Laptop", vram: "4 GB", tier: "FAST", status: "online" }
];

class SquadAPIClient {
  constructor() {
    this.nodes = structuredClone(MOCK_NODES);
    this.pcCompanion = {
      connected: true,
      workspace: "D:\\Projects\\SquadAI"
    };
  }

  async getNodes() {
    if (!CONFIG.USE_MOCK_BACKEND) {
      const res = await fetch(`${CONFIG.API_BASE_URL}/nodes`);
      return res.json();
    }
    return this.nodes;
  }

  async setNodeStatus(nodeId, status) {
    if (!CONFIG.USE_MOCK_BACKEND) {
      await fetch(`${CONFIG.API_BASE_URL}/nodes/${nodeId}/status`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status })
      });
      return this.getNodes();
    }
    const node = this.nodes.find((n) => n.node_id === nodeId);
    if (node) node.status = status;
    return this.nodes;
  }

  async wakeNode(nodeId) {
    if (!CONFIG.USE_MOCK_BACKEND) {
      await fetch(`${CONFIG.API_BASE_URL}/nodes/${nodeId}/wake`, { method: "POST" });
      return this.getNodes();
    }
    const node = this.nodes.find((n) => n.node_id === nodeId);
    if (node) {
      node.status = "waking";
      setTimeout(() => {
        node.status = "online";
      }, 2200);
    }
    return this.nodes;
  }

  async getPCStatus() {
    if (!CONFIG.USE_MOCK_BACKEND) {
      const res = await fetch(`${CONFIG.API_BASE_URL}/companion/status`);
      return res.json();
    }
    return this.pcCompanion;
  }

async sendMessage({ chatId, text, agent, searchMode, pcAccess, pcPermissions, attachments, locale }) {
    if (!CONFIG.USE_MOCK_BACKEND) {
      const formData = new FormData();
      formData.append("text", text);
      formData.append("agent", agent);
      formData.append("search_mode", searchMode);
      formData.append("pc_access", String(pcAccess));
      formData.append("pc_permissions", JSON.stringify(pcPermissions || {}));
      formData.append("locale", locale);
      attachments.forEach((att) => {
        if (att.file) formData.append("files", att.file);
      });

      const res = await fetch(`${CONFIG.API_BASE_URL}/chats/${chatId}/message`, {
        method: "POST",
        body: formData
      });
      return res.json();
    }

    const onlineNodes = this.nodes.filter((n) => n.status === "online");
    const chosenNode =
      onlineNodes.find((n) => n.tier === "DEEP") ||
      onlineNodes[0] ||
      { name: "Queue (Waiting GPU)", tier: "QUEUED" };

    await new Promise((r) => setTimeout(r, 650));

    const attSummary =
      attachments.length > 0
        ? `\n📎 **Attachments (${attachments.length}):** ${attachments.map((a) => a.name).join(", ")}`
        : "";

    const activeScopes = [];
    if (pcPermissions?.screen) activeScopes.push("Screen & Mouse");
    if (pcPermissions?.terminal) activeScopes.push("Terminal");
    if (pcPermissions?.files) activeScopes.push("Files");

    const pcSummary = pcAccess
      ? `\n🤖 **AI PC Control:** Active (${activeScopes.join(", ") || "View only"})`
      : "";
    const torSummary =
      searchMode === "tor" ? `\n🧅 **Transport:** Isolated Tor MCP (Fail-closed)` : "";

    const replies = {
      legal_pro: `**Legal Pro · Spanish Law Analysis**\n\nReviewed request: *"${text}"*${attSummary}${torSummary}\n\n• **Applicable Norm:** Estatuto de los Trabajadores (Art. 56) & BOE consolidated text.\n• **Verification:** Statutory references checked against official BOE index.`,
      math_pro: `**Math Pro · Symbolic & Numerical Check**\n\nInput: *"${text}"*${attSummary}\n\n• **Engine:** SymPy + Z3 Verification Pipeline\n• **Result:** Step-by-step derivation completed and symbolically verified.`,
      developer_studio: `**Developer Studio · Multi-Agent Patch**\n\nTask: *"${text}"*${attSummary}${pcSummary}\n\n• **Plan:** Analyzed repository structure → generated patch → ready for diff review.`,
      image_studio: `**Image Studio · ComfyUI Router**\n\nPrompt enhanced & routed to workflow \`sdxl_photoreal_v2.json\`.${attSummary}`,
      documents: `**Document Studio**\n\nProcessed request: *"${text}"*${attSummary}${pcSummary}\n\n• Deliverable ready for export.`,
      research: `**Deep Research**\n\nQuery: *"${text}"*${torSummary}\n\n• Cross-checked primary sources with citations.`,
      automations: `**Automation Scheduled**\n\nRule created: *"${text}"*\n• Persisted on Raspberry Pi scheduler.`,
      auto: `**SquadAI (${chosenNode.name})**\n\nProcessed: *"${text}"*${attSummary}${pcSummary}${torSummary}`
    };

    return {
      role: "assistant",
      agent,
      node_name: chosenNode.name,
      verified: ["legal_pro", "math_pro"].includes(agent),
      content: replies[agent] || replies.auto
    };
  }
}

export const api = new SquadAPIClient();