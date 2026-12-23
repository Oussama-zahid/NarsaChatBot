/** Implémentation SIMULÉE des conversations — même interface que http/conversationApi.js. */
import { createId } from '@/utils/id';
import { ApiError, ERROR_CODES } from '../errors';
import { toFeedback, toFeedbackPayload } from '../http/mappers';
import { mockDb } from './mockDatabase';
import { delay, randomBetween } from './mockUtils';

export const mockConversationApi = {
  async list({ signal } = {}) {
    await delay(randomBetween(300, 650), signal);
    return mockDb.listConversations();
  },

  async create({ title } = {}, { signal } = {}) {
    await delay(randomBetween(120, 250), signal);
    const now = new Date().toISOString();
    return mockDb.insertConversation({ id: createId('conv'), title: title || null, createdAt: now, updatedAt: now });
  },

  async getMessages(conversationId, { signal } = {}) {
    await delay(randomBetween(250, 550), signal);
    const messages = mockDb.getMessages(conversationId);
    if (!messages) throw new ApiError(ERROR_CODES.NOT_FOUND, { status: 404 });
    return messages;
  },

  async remove(conversationId, { signal } = {}) {
    await delay(randomBetween(200, 400), signal);
    if (!mockDb.deleteConversation(conversationId)) {
      throw new ApiError(ERROR_CODES.NOT_FOUND, { status: 404 });
    }
  },

  async setFeedback(conversationId, messageId, feedback, { signal } = {}) {
    await delay(randomBetween(120, 250), signal);
    const updated = mockDb.updateMessage(conversationId, messageId, { feedback: toFeedbackPayload(feedback) });
    if (!updated) throw new ApiError(ERROR_CODES.NOT_FOUND, { status: 404 });
    return toFeedback(updated.feedback);
  },
};
