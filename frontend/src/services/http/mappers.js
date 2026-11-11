/**
 * Adaptateurs entre le format JSON du Backend et le modèle de l'interface.
 * Lorsque le contrat définitif sera connu, seules ces fonctions changeront.
 *
 * Modèle interne :
 *   Conversation { id, title, createdAt, updatedAt }
 *   Message      { id, role: 'user' | 'assistant', content, createdAt, sources: Source[] }
 *   Source       { title, url, excerpt }
 */
import { safeUrl } from '@/utils/url';

/** Première valeur définie parmi plusieurs noms de champ possibles (snake_case / camelCase…). */
function pick(obj, ...keys) {
  if (!obj || typeof obj !== 'object') return undefined;
  for (const key of keys) {
    if (obj[key] !== undefined && obj[key] !== null) return obj[key];
  }
  return undefined;
}

function toIsoDate(value) {
  if (value === undefined || value === null) return new Date().toISOString();
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? new Date().toISOString() : d.toISOString();
}

function toRole(value) {
  const role = String(value ?? '').toLowerCase();
  return ['user', 'human', 'client'].includes(role) ? 'user' : 'assistant';
}

export function toSource(raw) {
  if (typeof raw === 'string') {
    const url = safeUrl(raw);
    return { title: url ? raw : raw.slice(0, 120), url, excerpt: null };
  }
  const url = safeUrl(pick(raw, 'url', 'link', 'href'));
  return {
    title: String(pick(raw, 'title', 'document', 'name', 'source') ?? url ?? 'Source'),
    url,
    excerpt: pick(raw, 'excerpt', 'snippet', 'content', 'text') ?? null,
  };
}

export function toSources(raw) {
  return Array.isArray(raw) ? raw.map(toSource) : [];
}

export function toConversation(raw) {
  const createdAt = toIsoDate(pick(raw, 'created_at', 'createdAt'));
  return {
    id: String(pick(raw, 'id', '_id', 'conversation_id', 'conversationId')),
    title: pick(raw, 'title', 'name') ?? null,
    createdAt,
    updatedAt: toIsoDate(pick(raw, 'updated_at', 'updatedAt', 'last_activity', 'lastActivity') ?? createdAt),
  };
}

export function toMessage(raw) {
  return {
    id: String(pick(raw, 'id', '_id', 'message_id', 'messageId') ?? `srv_${Math.random().toString(36).slice(2)}`),
    role: toRole(pick(raw, 'role', 'sender', 'author')),
    content: String(pick(raw, 'content', 'text', 'message', 'answer') ?? ''),
    createdAt: toIsoDate(pick(raw, 'created_at', 'createdAt', 'timestamp')),
    sources: toSources(pick(raw, 'sources', 'references')),
  };
}

/** Corps de la requête POST /chat. */
export function toSendMessagePayload({ conversationId, content, history }) {
  return {
    conversation_id: conversationId,
    message: content,
    history: history?.map(({ role, content: text }) => ({ role, content: text })) ?? [],
  };
}

/**
 * Réponse de POST /chat. Formats acceptés :
 *   { message: {...}, user_message?: {...}, conversation?: {...} }
 *   { answer: "...", sources: [...], conversation_id?: "..." }
 */
export function toChatResponse(data) {
  const assistantRaw =
    pick(data, 'message', 'assistant_message', 'assistantMessage', 'reply') ??
    { role: 'assistant', content: pick(data, 'answer', 'content', 'text'), sources: data?.sources };

  const assistantMessage = toMessage(typeof assistantRaw === 'string' ? { content: assistantRaw } : assistantRaw);
  assistantMessage.role = 'assistant';
  if (assistantMessage.sources.length === 0 && Array.isArray(data?.sources)) {
    assistantMessage.sources = toSources(data.sources);
  }

  const userRaw = pick(data, 'user_message', 'userMessage');
  const conversationRaw = pick(data, 'conversation');

  return {
    assistantMessage,
    userMessage: userRaw ? { ...toMessage(userRaw), role: 'user' } : null,
    conversation: conversationRaw ? toConversation(conversationRaw) : null,
  };
}

/** Extrait une liste quel que soit l'emballage ({ items }, { data }, tableau brut…). */
export function unwrapList(data, ...keys) {
  if (Array.isArray(data)) return data;
  for (const key of [...keys, 'items', 'data', 'results']) {
    if (Array.isArray(data?.[key])) return data[key];
  }
  return [];
}
