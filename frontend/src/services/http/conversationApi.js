/** Implémentation RÉELLE (REST) de la gestion des conversations. */
import { api } from '../api';
import { ENDPOINTS } from '../endpoints';
import { toConversation, toFeedback, toFeedbackPayload, toMessage, unwrapList } from './mappers';

export const httpConversationApi = {
  async list({ signal } = {}) {
    const { data } = await api.get(ENDPOINTS.conversations(), { signal });
    return unwrapList(data, 'conversations').map(toConversation);
  },

  async create({ title } = {}, { signal } = {}) {
    const { data } = await api.post(ENDPOINTS.conversations(), { title }, { signal });
    return toConversation(data?.conversation ?? data);
  },

  async getMessages(conversationId, { signal } = {}) {
    const { data } = await api.get(ENDPOINTS.conversationMessages(conversationId), { signal });
    return unwrapList(data, 'messages').map(toMessage);
  },

  async remove(conversationId, { signal } = {}) {
    await api.delete(ENDPOINTS.conversation(conversationId), { signal });
  },

  /** Enregistre l'avis (👍 / 👎, signalement) sur une réponse ; renvoie l'avis enregistré. */
  async setFeedback(conversationId, messageId, feedback, { signal } = {}) {
    const { data } = await api.put(ENDPOINTS.messageFeedback(conversationId, messageId), toFeedbackPayload(feedback), {
      signal,
    });
    return toFeedback(data?.feedback);
  },
};
