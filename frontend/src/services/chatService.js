/**
 * Service de chat utilisé par l'application.
 * Choisit l'implémentation selon VITE_USE_MOCK_API — les composants
 * n'ont jamais connaissance du mode utilisé.
 */
import { env } from '@/config/env';
import { httpChatApi } from './http/chatApi';
import { mockChatApi } from './mock/mockChatApi';

const impl = env.useMockApi ? mockChatApi : httpChatApi;

export const chatService = {
  sendMessage: (input, options) => impl.sendMessage(input, options),
};
