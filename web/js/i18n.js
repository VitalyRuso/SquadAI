/**
 * SquadAI Localization Engine (EN / ES / RU)
 * Loads web/locales/{lang}.json with automatic fallback to English.
 */

import { CONFIG } from "./config.js";

class I18nManager {
  constructor() {
    this.locale = this.detectInitialLocale();
    this.dictionaries = {};
  }

  detectInitialLocale() {
    const saved = localStorage.getItem("squadai_locale");
    if (saved && CONFIG.SUPPORTED_LOCALES.includes(saved)) return saved;
    const nav = (navigator.language || "en").slice(0, 2).toLowerCase();
    return CONFIG.SUPPORTED_LOCALES.includes(nav) ? nav : CONFIG.DEFAULT_LOCALE;
  }

  async init() {
    await Promise.all(
      CONFIG.SUPPORTED_LOCALES.map(async (lang) => {
        try {
          const res = await fetch(`./locales/${lang}.json`);
          if (res.ok) {
            this.dictionaries[lang] = await res.json();
          }
        } catch (err) {
          console.warn(`[i18n] Could not fetch ./locales/${lang}.json over current protocol`, err);
        }
      })
    );
  }

  setLocale(lang) {
    if (!CONFIG.SUPPORTED_LOCALES.includes(lang)) return;
    this.locale = lang;
    localStorage.setItem("squadai_locale", lang);
    document.documentElement.lang = lang;
  }

  resolvePath(obj, path) {
    return path.split(".").reduce((acc, part) => (acc && acc[part] !== undefined ? acc[part] : undefined), obj);
  }

  t(key, vars = {}) {
    let val =
      this.resolvePath(this.dictionaries[this.locale], key) ??
      this.resolvePath(this.dictionaries["en"], key) ??
      key;

    if (typeof val === "string") {
      Object.entries(vars).forEach(([k, v]) => {
        val = val.replaceAll(`{${k}}`, String(v));
      });
    }
    return val;
  }
}

export const i18n = new I18nManager();