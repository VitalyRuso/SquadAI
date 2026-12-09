/**
 * SquadAI Central Frontend Configuration
 * Edit this file to connect your Raspberry Pi FastAPI Gateway,
 * customize allowed upload formats, or configure PC Access defaults.
 */

export const CONFIG = {
  // Set to false once your Raspberry Pi FastAPI backend is live
  USE_MOCK_BACKEND: true,
  API_BASE_URL: "/api",
  POLL_NODES_INTERVAL_MS: 5000,
  SUPPORTED_LOCALES: ["en", "es", "ru"],
  DEFAULT_LOCALE: "en"
};

/**
 * Allowed file upload formats for the '+' attachment menu.
 * Add or remove extensions here to match your backend parsers.
 */
export const UPLOAD_CONFIG = {
  maxFileSizeMB: 25,
  maxFilesPerMessage: 5,
  categories: {
    image: {
      id: "image",
      icon: "📷",
      accept: ".png,.jpg,.jpeg,.webp",
      extensions: ["png", "jpg", "jpeg", "webp"],
      suggestedAgent: "image_studio"
    },
    document: {
      id: "document",
      icon: "📄",
      accept: ".pdf,.docx,.xlsx,.pptx,.txt,.md,.csv",
      extensions: ["pdf", "docx", "xlsx", "pptx", "txt", "md", "csv"],
      suggestedAgent: "documents"
    },
    code: {
      id: "code",
      icon: "💻",
      accept: ".py,.js,.ts,.tsx,.json,.yaml,.yml,.html,.css,.sql,.sh,.zip",
      extensions: ["py", "js", "ts", "tsx", "json", "yaml", "yml", "html", "css", "sql", "sh", "zip"],
      suggestedAgent: "developer_studio"
    }
  }
};

/**
 * Agent Registry (order matches the 8-card home grid)
 */
export const AGENTS = [
  { id: "auto", icon: "✨", color: "#818cf8" },
  { id: "legal_pro", icon: "⚖️", color: "#fbbf24" },
  { id: "math_pro", icon: "📐", color: "#34d399" },
  { id: "developer_studio", icon: "💻", color: "#38bdf8" },
  { id: "image_studio", icon: "🎨", color: "#f472b6" },
  { id: "documents", icon: "📄", color: "#a78bfa" },
  { id: "research", icon: "🔎", color: "#2dd4bf" },
  { id: "automations", icon: "⏱️", color: "#fb923c" }
];