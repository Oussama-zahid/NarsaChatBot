import { describe, expect, it } from 'vitest';
import { toChatResponse, toConversation, toMessage, toSendMessagePayload, unwrapList } from './mappers';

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

  it('déballe les listes', () => {
    expect(unwrapList([1])).toEqual([1]);
    expect(unwrapList({ conversations: [2] }, 'conversations')).toEqual([2]);
    expect(unwrapList({ items: [3] })).toEqual([3]);
    expect(unwrapList(null)).toEqual([]);
  });
});
