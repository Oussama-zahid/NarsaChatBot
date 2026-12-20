/** Implémentation RÉELLE (REST) de l'envoi de messages. */
import { api } from '../api';
import { ENDPOINTS } from '../endpoints';
import { toChatResponse, toSendMessagePayload } from './mappers';

export const httpChatApi = {
  /**
   * @param {{ conversationId: string, content: string, history?: {role, content}[] }} input
   * @returns {Promise<{ assistantMessage, userMessage: object|null, conversation: object|null }>}
   */
  async sendMessage(input, { signal } = {}) {
    const { data } = await api.post(ENDPOINTS.chat(), toSendMessagePayload(input), { signal });
    return toChatResponse(data);
  },
};
