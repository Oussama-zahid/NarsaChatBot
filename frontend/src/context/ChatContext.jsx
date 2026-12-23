/**
 * État global du chat : conversations, messages et générations en cours.
 *
 * Deux contextes distincts pour limiter les re-rendus :
 *  - ChatStateContext   : données (changent souvent)
 *  - ChatActionsContext : fonctions (stables, ne provoquent jamais de re-rendu)
 */
import { createContext, useCallback, useEffect, useMemo, useReducer, useRef } from 'react';
import { chatService } from '@/services/chatService';
import { conversationService } from '@/services/conversationService';
import { ERROR_CODES, isCanceled, toApiError } from '@/services/errors';
import { createId, deriveTitle } from '@/utils/id';

// eslint-disable-next-line react-refresh/only-export-components
export const ChatStateContext = createContext(null);
// eslint-disable-next-line react-refresh/only-export-components
export const ChatActionsContext = createContext(null);

const HISTORY_LENGTH = 10;

const initialState = {
  conversations: [],
  conversationsStatus: 'idle', // idle | loading | success | error
  conversationsError: null,
  messagesById: {}, // { [conversationId]: Message[] }
  messagesStatus: {}, // { [conversationId]: idle | loading | success | error }
  messagesError: {}, // { [conversationId]: ApiError }
  pendingById: {}, // { [conversationId]: true } pendant la génération
};

/* ------------------------------------------------------------------ */
/* Reducer                                                             */
/* ------------------------------------------------------------------ */

const byActivity = (a, b) => new Date(b.updatedAt) - new Date(a.updatedAt);

function upsertConversation(list, conversation) {
  const exists = list.some((c) => c.id === conversation.id);
  const next = exists
    ? list.map((c) => (c.id === conversation.id ? { ...c, ...conversation, title: conversation.title ?? c.title } : c))
    : [conversation, ...list];
  return next.sort(byActivity);
}

const withoutKey = (obj, key) => {
  if (!(key in obj)) return obj;
  const copy = { ...obj };
  delete copy[key];
  return copy;
};

const setKey = (obj, key, value) => ({ ...obj, [key]: value });

function updateMessages(state, conversationId, updater) {
  return setKey(state.messagesById, conversationId, updater(state.messagesById[conversationId] ?? []));
}

function chatReducer(state, action) {
  switch (action.type) {
    case 'CONVERSATIONS_LOADING':
      return { ...state, conversationsStatus: 'loading', conversationsError: null };

    case 'CONVERSATIONS_LOADED':
      return { ...state, conversationsStatus: 'success', conversations: [...action.conversations].sort(byActivity) };

    case 'CONVERSATIONS_FAILED':
      return { ...state, conversationsStatus: 'error', conversationsError: action.error };

    case 'CONVERSATION_CREATED':
      return {
        ...state,
        conversations: upsertConversation(state.conversations, action.conversation),
        messagesById: setKey(state.messagesById, action.conversation.id, []),
        messagesStatus: setKey(state.messagesStatus, action.conversation.id, 'success'),
      };

    case 'CONVERSATION_REMOVED':
      return {
        ...state,
        conversations: state.conversations.filter((c) => c.id !== action.conversationId),
        messagesById: withoutKey(state.messagesById, action.conversationId),
        messagesStatus: withoutKey(state.messagesStatus, action.conversationId),
        messagesError: withoutKey(state.messagesError, action.conversationId),
        pendingById: withoutKey(state.pendingById, action.conversationId),
      };

    case 'MESSAGES_LOADING':
      return {
        ...state,
        messagesStatus: setKey(state.messagesStatus, action.conversationId, 'loading'),
        messagesError: withoutKey(state.messagesError, action.conversationId),
      };

    case 'MESSAGES_LOADED':
      // Ne jamais écraser des messages locaux plus récents (conversation créée côté client)
      if (state.messagesStatus[action.conversationId] === 'success') return state;
      return {
        ...state,
        messagesById: setKey(
          state.messagesById,
          action.conversationId,
          action.messages.map((m) => ({ ...m, status: 'sent', error: null })),
        ),
        messagesStatus: setKey(state.messagesStatus, action.conversationId, 'success'),
      };

    case 'MESSAGES_FAILED':
      return {
        ...state,
        messagesStatus: setKey(state.messagesStatus, action.conversationId, 'error'),
        messagesError: setKey(state.messagesError, action.conversationId, action.error),
      };

    case 'MESSAGE_SENDING':
      return {
        ...state,
        messagesById: updateMessages(state, action.conversationId, (list) => [...list, action.message]),
        pendingById: setKey(state.pendingById, action.conversationId, true),
      };

    case 'MESSAGE_REMOVED':
      return {
        ...state,
        messagesById: updateMessages(state, action.conversationId, (list) =>
          list.filter((m) => m.id !== action.messageId),
        ),
      };

    case 'REPLY_SUCCEEDED': {
      const { conversationId, messageId, userMessage, assistantMessage, conversation } = action;
      const known = state.conversations.find((c) => c.id === conversationId);
      return {
        ...state,
        messagesById: updateMessages(state, conversationId, (list) => [
          // L'identifiant local est conservé : la clé React reste stable (pas de re-montage)
          ...list.map((m) =>
            m.id === messageId
              ? { ...m, createdAt: userMessage?.createdAt ?? m.createdAt, status: 'sent', error: null }
              : m,
          ),
          { ...assistantMessage, status: 'sent', error: null },
        ]),
        pendingById: withoutKey(state.pendingById, conversationId),
        conversations: known
          ? upsertConversation(state.conversations, {
              ...known,
              ...(conversation ?? {}),
              id: conversationId,
              updatedAt: conversation?.updatedAt ?? assistantMessage.createdAt,
            })
          : state.conversations,
      };
    }

    case 'MESSAGE_UPDATED':
      return {
        ...state,
        messagesById: updateMessages(state, action.conversationId, (list) =>
          list.map((m) => (m.id === action.messageId ? { ...m, ...action.patch } : m)),
        ),
      };

    case 'REPLY_FAILED':
      return {
        ...state,
        messagesById: updateMessages(state, action.conversationId, (list) =>
          list.map((m) => (m.id === action.messageId ? { ...m, status: 'error', error: action.error } : m)),
        ),
        pendingById: withoutKey(state.pendingById, action.conversationId),
      };

    default:
      return state;
  }
}

/* ------------------------------------------------------------------ */
/* Provider                                                            */
/* ------------------------------------------------------------------ */

export function ChatProvider({ children }) {
  const [state, dispatch] = useReducer(chatReducer, initialState);

  const stateRef = useRef(state);
  useEffect(() => {
    stateRef.current = state;
  }, [state]);

  /** Contrôleurs d'annulation des générations en cours, par conversation. */
  const replyControllers = useRef(new Map());
  /** Chargements de messages en cours, par conversation (évite les doublons). */
  const messageLoads = useRef(new Map());
  /** Conversations dont les messages sont déjà connus localement. */
  const loadedConversations = useRef(new Set());
  const listController = useRef(null);

  const loadConversations = useCallback(async () => {
    listController.current?.abort();
    const controller = new AbortController();
    listController.current = controller;
    dispatch({ type: 'CONVERSATIONS_LOADING' });
    try {
      const conversations = await conversationService.list({ signal: controller.signal });
      dispatch({ type: 'CONVERSATIONS_LOADED', conversations });
    } catch (err) {
      const error = toApiError(err);
      if (!isCanceled(error)) dispatch({ type: 'CONVERSATIONS_FAILED', error });
    }
  }, []);

  const ensureMessages = useCallback((conversationId) => {
    if (!conversationId) return;
    if (loadedConversations.current.has(conversationId)) return;
    // Un chargement annulé (ex. démontage) ne doit pas bloquer une nouvelle tentative
    const inFlight = messageLoads.current.get(conversationId);
    if (inFlight && !inFlight.signal.aborted) return;

    const controller = new AbortController();
    messageLoads.current.set(conversationId, controller);
    dispatch({ type: 'MESSAGES_LOADING', conversationId });

    conversationService
      .getMessages(conversationId, { signal: controller.signal })
      .then((messages) => {
        loadedConversations.current.add(conversationId);
        dispatch({ type: 'MESSAGES_LOADED', conversationId, messages });
      })
      .catch((err) => {
        const error = toApiError(err);
        if (!isCanceled(error)) dispatch({ type: 'MESSAGES_FAILED', conversationId, error });
      })
      .finally(() => {
        if (messageLoads.current.get(conversationId) === controller) messageLoads.current.delete(conversationId);
      });
  }, []);

  /** Demande une réponse pour un message utilisateur déjà affiché. */
  const requestReply = useCallback(async (conversationId, message) => {
    const controller = new AbortController();
    replyControllers.current.set(conversationId, controller);

    const history = (stateRef.current.messagesById[conversationId] ?? [])
      .filter((m) => m.status === 'sent')
      .slice(-HISTORY_LENGTH)
      .map(({ role, content }) => ({ role, content }));

    try {
      const result = await chatService.sendMessage(
        { conversationId, content: message.content, history },
        { signal: controller.signal },
      );
      dispatch({ type: 'REPLY_SUCCEEDED', conversationId, messageId: message.id, ...result });
    } catch (err) {
      dispatch({ type: 'REPLY_FAILED', conversationId, messageId: message.id, error: toApiError(err) });
    } finally {
      if (replyControllers.current.get(conversationId) === controller) replyControllers.current.delete(conversationId);
    }
  }, []);

  /**
   * Envoie une question. Sans conversationId, une conversation est d'abord créée
   * (onConversationCreated permet alors de naviguer vers elle).
   * Lève une ApiError uniquement si la création de la conversation échoue ;
   * les erreurs de génération sont stockées sur le message (statut « error »).
   */
  const sendMessage = useCallback(
    async ({ conversationId, content, onConversationCreated }) => {
      const text = content.trim();
      if (!text) return null;
      let targetId = conversationId;
      if (targetId && replyControllers.current.has(targetId)) return targetId; // génération déjà en cours

      if (!targetId) {
        const conversation = await conversationService.create({ title: deriveTitle(text) });
        loadedConversations.current.add(conversation.id);
        dispatch({ type: 'CONVERSATION_CREATED', conversation });
        targetId = conversation.id;
        onConversationCreated?.(conversation);
      }

      const message = {
        id: createId('local'),
        role: 'user',
        content: text,
        createdAt: new Date().toISOString(),
        sources: [],
        status: 'sending',
        error: null,
      };
      dispatch({ type: 'MESSAGE_SENDING', conversationId: targetId, message });
      await requestReply(targetId, message);
      return targetId;
    },
    [requestReply],
  );

  /** Renvoie un message en échec (il est replacé en fin de conversation). */
  const retryMessage = useCallback(
    async (conversationId, messageId) => {
      if (replyControllers.current.has(conversationId)) return;
      const failed = stateRef.current.messagesById[conversationId]?.find((m) => m.id === messageId);
      if (!failed) return;
      dispatch({ type: 'MESSAGE_REMOVED', conversationId, messageId });
      await sendMessage({ conversationId, content: failed.content });
    },
    [sendMessage],
  );

  const stopGeneration = useCallback((conversationId) => {
    replyControllers.current.get(conversationId)?.abort();
  }, []);

  /** Enregistre l'avis (👍 / 👎, signalement) sur une réponse. Lève une ApiError en cas d'échec. */
  const setFeedback = useCallback(async (conversationId, messageId, feedback) => {
    try {
      const saved = await conversationService.setFeedback(conversationId, messageId, feedback);
      dispatch({ type: 'MESSAGE_UPDATED', conversationId, messageId, patch: { feedback: saved } });
      return saved;
    } catch (err) {
      throw toApiError(err);
    }
  }, []);

  /** Supprime une conversation. Lève une ApiError en cas d'échec. */
  const deleteConversation = useCallback(async (conversationId) => {
    try {
      await conversationService.remove(conversationId);
    } catch (err) {
      const error = toApiError(err);
      // Déjà supprimée côté serveur : on la retire aussi localement
      if (error.code !== ERROR_CODES.NOT_FOUND) throw error;
    }
    replyControllers.current.get(conversationId)?.abort();
    messageLoads.current.get(conversationId)?.abort();
    loadedConversations.current.delete(conversationId);
    dispatch({ type: 'CONVERSATION_REMOVED', conversationId });
  }, []);

  // Chargement initial de l'historique + annulation de toutes les requêtes au démontage
  useEffect(() => {
    const replies = replyControllers.current;
    const loads = messageLoads.current;
    loadConversations();
    return () => {
      listController.current?.abort();
      replies.forEach((c) => c.abort());
      loads.forEach((c) => c.abort());
    };
  }, [loadConversations]);

  const actions = useMemo(
    () => ({
      loadConversations,
      ensureMessages,
      sendMessage,
      retryMessage,
      stopGeneration,
      deleteConversation,
      setFeedback,
    }),
    [loadConversations, ensureMessages, sendMessage, retryMessage, stopGeneration, deleteConversation, setFeedback],
  );

  return (
    <ChatActionsContext.Provider value={actions}>
      <ChatStateContext.Provider value={state}>{children}</ChatStateContext.Provider>
    </ChatActionsContext.Provider>
  );
}
