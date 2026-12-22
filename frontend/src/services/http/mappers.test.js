import { describe, expect, it } from 'vitest';
import {
  toChatResponse,
  toConversation,
  toFeedback,
  toFeedbackPayload,
  toMessage,
  toSendMessagePayload,
  toTrace,
  unwrapList,
} from './mappers';

describe('mappers Backend → interface', () => {
  it('accepte snake_case et camelCase', () => {
    const conv = toConversation({ _id: 42, title: 'Test', created_at: '2026-11-11T10:00:00Z' });
    expect(conv).toMatchObject({ id: '42', title: 'Test', createdAt: '2026-11-11T10:00:00.000Z' });
    expect(conv.updatedAt).toBe(conv.createdAt);
  });

  it('normalise le rôle et le contenu des messages', () => {
    const msg = toMessage({ id: 1, sender: 'bot', text: 'Bonjour', timestamp: '2026-11-11T10:00:00Z' });
    expect(msg).toMatchObject({ id: '1', role: 'assistant', content: 'Bonjour', sources: [] });
    expect(toMessage({ role: 'user', content: 'x' }).role).toBe('user');
  });

  it('neutralise les URL de sources dangereuses', () => {
    const msg = toMessage({ content: 'x', sources: [{ title: 'A', url: 'javascript:alert(1)' }, 'https://exemple.ma'] });
    expect(msg.sources[0].url).toBeNull();
    expect(msg.sources[1].url).toBe('https://exemple.ma');
  });

  it('lit une réponse de chat au format { answer, sources }', () => {
    const res = toChatResponse({ answer: 'Réponse', sources: [{ document: 'doc.pdf', score: 0.9 }] });
    expect(res.assistantMessage).toMatchObject({ role: 'assistant', content: 'Réponse' });
    expect(res.assistantMessage.sources[0].title).toBe('doc.pdf');
    expect(res.userMessage).toBeNull();
  });

  it('lit une réponse de chat au format { message, conversation }', () => {
    const res = toChatResponse({ message: { id: 'm1', content: 'Ok' }, conversation: { id: 'c1', title: 'T' } });
    expect(res.assistantMessage.id).toBe('m1');
    expect(res.conversation).toMatchObject({ id: 'c1', title: 'T' });
  });

  it('construit le corps de POST /chat', () => {
    expect(toSendMessagePayload({ conversationId: 'c1', content: 'Q', history: [{ role: 'user', content: 'a', id: 'x' }] })).toEqual({
      conversation_id: 'c1',
      message: 'Q',
      history: [{ role: 'user', content: 'a' }],
    });
  });

  it('lit la trace réelle de l’AI Engine relayée par le Backend', () => {
    const trace = toTrace({
      request_id: 'rid-1',
      search_query: 'est-ce que téléphone en main dans voiture interdit ?',
      rewritten: true,
      themes: ['telephone'],
      outcome: 'answered',
      answer_mode: 'extractive',
      min_score: 0.8,
      retrieved: 5,
      above_threshold: 4,
      passages: [{ document: 'Fiche R2', section: 'Téléphone', score: 0.91, cited: true }],
      steps: [{ name: 'retrieval', duration_ms: 2.5 }],
      total_ms: 7.1,
    });
    expect(trace).toMatchObject({
      requestId: 'rid-1',
      rewritten: true,
      themes: ['telephone'],
      minScore: 0.8,
      aboveThreshold: 4,
      steps: [{ name: 'retrieval', durationMs: 2.5 }],
      passages: [{ document: 'Fiche R2', section: 'Téléphone', score: 0.91, cited: true }],
      totalMs: 7.1,
    });
  });

  it('lit le nom du modèle qui a rédigé la réponse, absent en mode extractif', () => {
    const base = { outcome: 'answered', steps: [{ name: 'generation', duration_ms: 4200 }] };
    expect(toTrace({ ...base, answer_mode: 'generative', model: 'qwen3:8b' })).toMatchObject({
      answerMode: 'generative',
      model: 'qwen3:8b',
    });
    expect(toTrace({ ...base, answer_mode: 'extractive' }).model).toBeNull();
  });

  it('n’invente aucune trace quand le serveur n’en renvoie pas', () => {
    expect(toTrace(undefined)).toBeNull();
    expect(toTrace({ outcome: 'answered' })).toBeNull(); // pas d'étapes : rien à afficher
    expect(toMessage({ role: 'assistant', content: 'x' })).toMatchObject({ trace: null, feedback: null });
  });

  it('lit et construit l’avis sur une réponse', () => {
    expect(toFeedback({ rating: 'down', reported: true, comment: 'Faux' })).toEqual({
      rating: 'down',
      reported: true,
      comment: 'Faux',
    });
    expect(toFeedback({ rating: 'peut-être' })).toEqual({ rating: null, reported: false, comment: null });
    expect(toFeedbackPayload({ rating: 'up', comment: '   ' })).toEqual({ rating: 'up', reported: false, comment: null });
  });

  it('déballe les listes', () => {
    expect(unwrapList([1])).toEqual([1]);
    expect(unwrapList({ conversations: [2] }, 'conversations')).toEqual([2]);
    expect(unwrapList({ items: [3] })).toEqual([3]);
    expect(unwrapList(null)).toEqual([]);
  });
});
