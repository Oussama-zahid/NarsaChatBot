/**
 * Adaptateurs entre le format JSON du Backend et le modèle de l'interface.
 * Lorsque le contrat définitif sera connu, seules ces fonctions changeront.
 *
 * Modèle interne :
 *   Conversation { id, title, createdAt, updatedAt }
 *   Message      { id, role: 'user' | 'assistant', content, createdAt, sources: Source[],
 *                  trace: Trace | null, feedback: Feedback | null }
 *   Source       { title, url, excerpt }
 *   Trace        ce que l'AI Engine a réellement fait (étapes exécutées, durées mesurées)
 *   Feedback     { rating: 'up' | 'down' | null, reported, comment }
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

const toNumber = (value) => (typeof value === 'number' && Number.isFinite(value) ? value : null);

/**
 * Trace de l'AI Engine (relayée par le Backend). Seules les étapes réellement
 * exécutées y figurent : l'interface n'en invente aucune. null si absente.
 */
export function toTrace(raw) {
  if (!raw || typeof raw !== 'object' || !Array.isArray(raw.steps)) return null;
  return {
    requestId: pick(raw, 'request_id', 'requestId') ?? null,
    searchQuery: pick(raw, 'search_query', 'searchQuery') ?? '',
    rewritten: Boolean(raw.rewritten),
    themes: Array.isArray(raw.themes) ? raw.themes.map(String) : [],
    outcome: raw.outcome ?? null,
    answerMode: pick(raw, 'answer_mode', 'answerMode') ?? null,
    // Modèle qui a rédigé la réponse (« qwen3:8b ») ; absent en mode extractif
    model: typeof raw.model === 'string' && raw.model ? raw.model : null,
    minScore: toNumber(pick(raw, 'min_score', 'minScore')),
    retrieved: toNumber(raw.retrieved),
    aboveThreshold: toNumber(pick(raw, 'above_threshold', 'aboveThreshold')),
    steps: raw.steps.map((step) => ({
      name: String(step?.name ?? ''),
      durationMs: toNumber(pick(step, 'duration_ms', 'durationMs')),
    })),
    passages: (Array.isArray(raw.passages) ? raw.passages : []).map((passage) => ({
      document: String(passage?.document ?? ''),
      section: String(passage?.section ?? ''),
      score: toNumber(passage?.score),
      cited: Boolean(passage?.cited),
    })),
    totalMs: toNumber(pick(raw, 'total_ms', 'totalMs')),
  };
}

export function toFeedback(raw) {
  if (!raw || typeof raw !== 'object') return null;
  return {
    rating: raw.rating === 'up' || raw.rating === 'down' ? raw.rating : null,
    reported: Boolean(raw.reported),
    comment: raw.comment ? String(raw.comment) : null,
  };
}

/** Corps de PUT /conversations/:id/messages/:messageId/feedback. */
export function toFeedbackPayload({ rating = null, reported = false, comment = null }) {
  return { rating, reported, comment: comment?.trim() || null };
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
    trace: toTrace(raw?.trace),
    feedback: toFeedback(raw?.feedback),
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

/* ------------------------------------------------------------------ */
/* Comptes et administration                                           */
/* ------------------------------------------------------------------ */

function toUser(raw) {
  return {
    id: String(raw.id),
    fullName: raw.full_name,
    email: raw.email,
    role: raw.role === 'admin' ? 'admin' : 'citizen',
  };
}

/** Réponse de POST /auth/login et /auth/register. */
export function toSession(raw) {
  return { token: raw.access_token, expiresAt: raw.expires_at, user: toUser(raw.user) };
}

export function toOverview(raw) {
  return {
    days: raw.days,
    totals: raw.totals,
    questions: raw.questions,
    activeUsers: raw.active_users,
    answerRate: raw.answer_rate,
    averageResponseMs: raw.average_response_ms,
    satisfaction: raw.satisfaction,
    perDay: raw.per_day.map((entry) => ({
      day: entry.day,
      questions: entry.questions,
      notFound: entry.not_found,
    })),
    outcomes: raw.outcomes,
    mainSources: raw.main_sources,
    languages: raw.languages,
  };
}

export function toAdminQuestion(raw) {
  return {
    id: raw.id,
    askedAt: toIsoDate(raw.asked_at),
    question: raw.question,
    answer: raw.answer,
    outcome: raw.outcome,
    language: raw.language,
    model: raw.model,
    responseMs: toNumber(raw.response_ms),
    sources: toSources(raw.sources),
    feedback: toFeedback(raw.feedback),
    user: toUser(raw.user),
  };
}

export function toAdminUser(raw) {
  return {
    ...toUser(raw),
    createdAt: toIsoDate(raw.created_at),
    lastLoginAt: raw.last_login_at ? toIsoDate(raw.last_login_at) : null,
    questions: raw.questions,
  };
}

/** Réponse de GET /chat/health : [{ name: 'database', status: 'up', … }]. */
export function toServices(raw) {
  return Object.entries(raw.services).map(([name, service]) => ({
    name,
    status: service.status,
    version: service.version,
    latencyMs: toNumber(service.latency_ms),
  }));
}
