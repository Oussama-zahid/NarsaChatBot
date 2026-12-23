/**
 * Implémentation SIMULÉE de l'administration — même interface que http/adminApi.js.
 * Les chiffres sont comptés sur les conversations du mode démo, pas inventés.
 */
import { mockDb } from './mockDatabase';
import { delay, randomBetween } from './mockUtils';

const DAY_MS = 24 * 60 * 60 * 1000;
const DEMO_USER = { id: 'demo', fullName: 'Citoyen de démonstration', email: 'citoyen@demo.ma', role: 'citizen' };

const pad = (value) => String(value).padStart(2, '0');
const dayKey = (date) => `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;

/** Questions et réponses de toutes les conversations, de la plus récente à la plus ancienne. */
function exchanges() {
  return mockDb
    .listConversations()
    .flatMap(({ id }) => {
      const messages = mockDb.getMessages(id) ?? [];
      return messages.flatMap((question, index) => {
        const answer = messages[index + 1];
        if (question.role !== 'user' || answer?.role !== 'assistant') return [];
        return [
          {
            id: answer.id,
            askedAt: question.createdAt,
            question: question.content,
            answer: answer.content,
            outcome: 'answered',
            language: 'fr',
            model: null,
            responseMs: new Date(answer.createdAt) - new Date(question.createdAt),
            sources: answer.sources ?? [],
            feedback: answer.feedback ?? null,
            user: DEMO_USER,
          },
        ];
      });
    })
    .sort((a, b) => new Date(b.askedAt) - new Date(a.askedAt));
}

function paginate(items, { page, pageSize }) {
  return { items: items.slice((page - 1) * pageSize, page * pageSize), total: items.length };
}

const matches = (texts, search) =>
  !search || texts.some((text) => text.toLowerCase().includes(search.trim().toLowerCase()));

export const mockAdminApi = {
  async overview(days, { signal } = {}) {
    await delay(randomBetween(200, 400), signal);
    const all = exchanges();
    const today = new Date();
    const perDay = Array.from({ length: days }, (_, index) => ({
      day: dayKey(new Date(today.getTime() - (days - 1 - index) * DAY_MS)),
      questions: 0,
      notFound: 0,
    }));
    const byDay = new Map(perDay.map((entry) => [entry.day, entry]));
    const recent = all.filter((item) => byDay.has(dayKey(new Date(item.askedAt))));
    recent.forEach((item) => (byDay.get(dayKey(new Date(item.askedAt))).questions += 1));

    const count = (test) => recent.filter(test).length;
    const up = count((item) => item.feedback?.rating === 'up');
    const down = count((item) => item.feedback?.rating === 'down');
    const total = recent.length;
    return {
      days,
      totals: { citizens: 1, admins: 1, conversations: mockDb.listConversations().length, questions: all.length },
      questions: total,
      activeUsers: total ? 1 : 0,
      answerRate: total ? 1 : null,
      averageResponseMs: total ? recent.reduce((sum, item) => sum + item.responseMs, 0) / total : null,
      satisfaction: {
        up,
        down,
        reported: count((item) => item.feedback?.reported),
        rate: up + down ? up / (up + down) : null,
      },
      perDay,
      outcomes: total ? [{ name: 'answered', count: total }] : [],
      mainSources: [],
      languages: total ? [{ name: 'fr', count: total }] : [],
    };
  },

  async questions(filters, { signal } = {}) {
    await delay(randomBetween(200, 400), signal);
    const { search, outcome, rating, reported } = filters;
    const found = exchanges().filter(
      (item) =>
        matches([item.question, item.user.fullName, item.user.email], search) &&
        (!outcome || item.outcome === outcome) &&
        (!rating || item.feedback?.rating === rating) &&
        (reported === undefined || Boolean(item.feedback?.reported) === reported),
    );
    return paginate(found, filters);
  },

  async users(filters, { signal } = {}) {
    await delay(randomBetween(200, 400), signal);
    const now = new Date().toISOString();
    const users = [{ ...DEMO_USER, createdAt: now, lastLoginAt: now, questions: exchanges().length }];
    return paginate(
      users.filter((user) => matches([user.fullName, user.email], filters.search)),
      filters,
    );
  },

  async services({ signal } = {}) {
    await delay(100, signal);
    return [];
  },
};
