/**
 * « Base de données » du mode démo, persistée dans localStorage
 * pour conserver l'historique entre deux rechargements de page.
 * Pour repartir de zéro : mockDb.reset() ou vider le stockage du site.
 */
import { storage } from '@/utils/storage';
import { createSeed } from './mockData';

const STORAGE_KEY = 'narsa.mock.db.v1';

let db = null;

const clone = (value) => structuredClone(value);

function load() {
  if (db) return db;
  const saved = storage.getJSON(STORAGE_KEY);
  db = saved && Array.isArray(saved.conversations) && saved.messages ? saved : createSeed();
  persist();
  return db;
}

function persist() {
  storage.setJSON(STORAGE_KEY, db);
}

export const mockDb = {
  listConversations() {
    return clone(load().conversations);
  },

  getConversation(id) {
    const found = load().conversations.find((c) => c.id === id);
    return found ? clone(found) : null;
  },

  insertConversation(conversation) {
    load().conversations.unshift(conversation);
    db.messages[conversation.id] = [];
    persist();
    return clone(conversation);
  },

  updateConversation(id, patch) {
    const conversation = load().conversations.find((c) => c.id === id);
    if (!conversation) return null;
    Object.assign(conversation, patch);
    persist();
    return clone(conversation);
  },

  deleteConversation(id) {
    const data = load();
    const before = data.conversations.length;
    data.conversations = data.conversations.filter((c) => c.id !== id);
    delete data.messages[id];
    persist();
    return data.conversations.length < before;
  },

  getMessages(id) {
    const list = load().messages[id];
    return list ? clone(list) : null;
  },

  appendMessages(id, newMessages) {
    const data = load();
    data.messages[id] = [...(data.messages[id] ?? []), ...newMessages];
    persist();
  },

  /** Modifie un message ; renvoie le message à jour, ou null s'il est introuvable. */
  updateMessage(id, messageId, patch) {
    const message = load().messages[id]?.find((m) => m.id === messageId);
    if (!message) return null;
    Object.assign(message, patch);
    persist();
    return clone(message);
  },

  reset() {
    db = createSeed();
    persist();
  },
};
