/**
 * Accès sécurisé à localStorage : ne lève jamais d'exception
 * (navigation privée, stockage plein ou désactivé).
 */
export const storage = {
  get(key) {
    try {
      return window.localStorage.getItem(key);
    } catch {
      return null;
    }
  },
  set(key, value) {
    try {
      window.localStorage.setItem(key, value);
      return true;
    } catch {
      return false;
    }
  },
  getJSON(key, fallback = null) {
    const raw = this.get(key);
    if (raw == null) return fallback;
    try {
      return JSON.parse(raw);
    } catch {
      return fallback;
    }
  },
  setJSON(key, value) {
    return this.set(key, JSON.stringify(value));
  },
  remove(key) {
    try {
      window.localStorage.removeItem(key);
    } catch {
      /* ignoré */
    }
  },
};
