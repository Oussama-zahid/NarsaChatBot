/**
 * Service de gestion des conversations utilisé par l'application.
 * Choisit l'implémentation selon VITE_USE_MOCK_API.
 */
import { env } from '@/config/env';
import { httpConversationApi } from './http/conversationApi';
import { mockConversationApi } from './mock/mockConversationApi';

const impl = env.useMockApi ? mockConversationApi : httpConversationApi;

export const conversationService = {
  list: (options) => impl.list(options),
  create: (input, options) => impl.create(input, options),
  getMessages: (conversationId, options) => impl.getMessages(conversationId, options),
  remove: (conversationId, options) => impl.remove(conversationId, options),
  setFeedback: (conversationId, messageId, feedback, options) =>
    impl.setFeedback(conversationId, messageId, feedback, options),
};

export const isMockMode = env.useMockApi;
