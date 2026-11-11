import { useContext, useMemo } from 'react';
import { ChatActionsContext, ChatStateContext } from '@/context/ChatContext';

const EMPTY = [];

export function useChatState() {
  const state = useContext(ChatStateContext);
  if (!state) throw new Error('useChatState doit être utilisé dans <ChatProvider>.');
  return state;
}

/** Actions uniquement : ne provoque pas de re-rendu lors des changements d'état. */
export function useChatActions() {
  const actions = useContext(ChatActionsContext);
  if (!actions) throw new Error('useChatActions doit être utilisé dans <ChatProvider>.');
  return actions;
}

/** État + actions du chat. */
export function useChat() {
  return { ...useChatState(), ...useChatActions() };
}

/** Conversation par identifiant (ou null). */
export function useConversation(conversationId) {
  const { conversations } = useChatState();
  return useMemo(
    () => (conversationId ? conversations.find((c) => c.id === conversationId) ?? null : null),
    [conversations, conversationId],
  );
}

/** Messages et états de chargement / génération d'une conversation. */
export function useConversationMessages(conversationId) {
  const { messagesById, messagesStatus, messagesError, pendingById } = useChatState();
  if (!conversationId) {
    return { messages: EMPTY, status: 'success', error: null, isPending: false };
  }
  return {
    messages: messagesById[conversationId] ?? EMPTY,
    status: messagesStatus[conversationId] ?? 'idle',
    error: messagesError[conversationId] ?? null,
    isPending: Boolean(pendingById[conversationId]),
  };
}
