/** Implémentation SIMULÉE de l'envoi de messages — même interface que http/chatApi.js. */
import { createId } from '@/utils/id';
import { ApiError, ERROR_CODES } from '../errors';
import { mockDb } from './mockDatabase';
import { findMockFailure, findMockResponse } from './mockResponses';
import { delay, randomBetween } from './mockUtils';

const FAILURES = {
  server: () => new ApiError(ERROR_CODES.SERVER, { status: 500, detail: 'Erreur simulée' }),
  network: () => new ApiError(ERROR_CODES.NETWORK, { detail: 'Réseau simulé indisponible' }),
  timeout: () => new ApiError(ERROR_CODES.TIMEOUT),
};

export const mockChatApi = {
  async sendMessage({ conversationId, content }, { signal } = {}) {
    const sentAt = new Date().toISOString();
    const failure = findMockFailure(content);

    // Délai de « génération » proportionnel (légèrement) à la longueur de la question
    await delay(failure === 'timeout' ? 3000 : randomBetween(900, 1800) + Math.min(content.length * 4, 800), signal);

    if (failure) throw FAILURES[failure]();
    if (!mockDb.getConversation(conversationId)) {
      throw new ApiError(ERROR_CODES.NOT_FOUND, { status: 404 });
    }

    const response = findMockResponse(content);
    const userMessage = { id: createId('msg'), role: 'user', content, createdAt: sentAt, sources: [] };
    const assistantMessage = {
      id: createId('msg'),
      role: 'assistant',
      content: response.content,
      createdAt: new Date().toISOString(),
      sources: response.sources,
    };

    mockDb.appendMessages(conversationId, [userMessage, assistantMessage]);
    const conversation = mockDb.updateConversation(conversationId, { updatedAt: assistantMessage.createdAt });

    return { userMessage, assistantMessage, conversation };
  },
};
