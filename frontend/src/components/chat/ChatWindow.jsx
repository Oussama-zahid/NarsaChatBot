import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router';
import { SquarePen } from 'lucide-react';
import Button from '@/components/common/Button';
import ErrorMessage from '@/components/common/ErrorMessage';
import { Skeleton } from '@/components/common/Loader';
import { useChatActions, useConversation, useConversationMessages } from '@/hooks/useChat';
import { useTranslation } from '@/hooks/useTranslation';
import { ERROR_CODES, toApiError } from '@/services/errors';
import ChatInput from './ChatInput';
import MessageList from './MessageList';
import WelcomeScreen from './WelcomeScreen';

function MessagesSkeleton() {
  const { t } = useTranslation();
  return (
    <div className="mx-auto w-full max-w-3xl flex-1 space-y-8 px-3 pt-8 sm:px-6" role="status" aria-label={t('conversation.loading')}>
      <Skeleton className="ms-auto h-11 w-2/3 rounded-2xl sm:w-1/2" />
      <div className="flex gap-3">
        <Skeleton className="hidden size-8 rounded-[9px] sm:block" />
        <div className="flex-1 space-y-2.5">
          <Skeleton className="h-4 w-1/3" />
          <Skeleton className="h-4 w-full" />
          <Skeleton className="h-4 w-11/12" />
          <Skeleton className="h-4 w-4/5" />
        </div>
      </div>
      <Skeleton className="ms-auto h-11 w-1/2 rounded-2xl sm:w-2/5" />
    </div>
  );
}

/**
 * Vue d'une conversation : messages (ou écran d'accueil) + zone de saisie.
 * conversationId = null → nouvelle conversation (créée au premier envoi).
 */
export default function ChatWindow({ conversationId }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { ensureMessages, sendMessage, retryMessage, stopGeneration, setFeedback } = useChatActions();
  const conversation = useConversation(conversationId);
  const { messages, status, error, isPending } = useConversationMessages(conversationId);

  const [draft, setDraft] = useState('');
  const [creatingText, setCreatingText] = useState(null); // question en attente de création de conversation
  const [sendError, setSendError] = useState(null);
  const inputRef = useRef(null);

  useEffect(() => {
    if (conversationId) ensureMessages(conversationId);
  }, [conversationId, ensureMessages]);

  // Focus automatique uniquement avec un pointeur précis (évite d'ouvrir le clavier sur mobile)
  useEffect(() => {
    if (window.matchMedia('(pointer: fine)').matches) inputRef.current?.focus();
  }, []);

  const handleSubmit = useCallback(async () => {
    const text = draft.trim();
    if (!text || isPending || creatingText) return;
    setDraft('');
    setSendError(null);
    if (!conversationId) setCreatingText(text);
    try {
      await sendMessage({
        conversationId,
        content: text,
        onConversationCreated: (created) => navigate(`/c/${created.id}`),
      });
    } catch (err) {
      // Seule la création de conversation peut échouer ici : on restaure la saisie
      setCreatingText(null);
      setDraft(text);
      setSendError(toApiError(err));
    }
  }, [draft, isPending, creatingText, conversationId, sendMessage, navigate]);

  const handleRetry = useCallback((messageId) => retryMessage(conversationId, messageId), [retryMessage, conversationId]);
  const handleStop = useCallback(() => stopGeneration(conversationId), [stopGeneration, conversationId]);
  const handleFeedback = useCallback(
    (messageId, feedback) => setFeedback(conversationId, messageId, feedback),
    [setFeedback, conversationId],
  );

  const handleSuggestion = useCallback((question) => {
    setDraft(question);
    requestAnimationFrame(() => {
      const el = inputRef.current;
      if (!el) return;
      el.focus();
      el.setSelectionRange(question.length, question.length);
    });
  }, []);

  // Pendant la création d'une conversation, on affiche déjà la question
  const pendingPreview = useMemo(
    () =>
      creatingText
        ? [{ id: 'pending', role: 'user', content: creatingText, createdAt: new Date().toISOString(), status: 'sending' }]
        : null,
    [creatingText],
  );

  const pageTitle = conversation?.title ? `${conversation.title} · ${t('app.name')}` : t('app.name');

  let body;
  if (pendingPreview) {
    body = <MessageList messages={pendingPreview} isPending />;
  } else if (conversationId && status === 'error' && error?.code === ERROR_CODES.NOT_FOUND) {
    return (
      <div className="flex flex-1 items-center justify-center py-10">
        <title>{`${t('conversation.notFoundTitle')} · ${t('app.name')}`}</title>
        <ErrorMessage error={t('conversation.notFoundText')} title={t('conversation.notFoundTitle')}>
          <Button icon={SquarePen} onClick={() => navigate('/')}>
            {t('sidebar.newConversation')}
          </Button>
        </ErrorMessage>
      </div>
    );
  } else if (conversationId && status === 'error') {
    body = (
      <div className="flex flex-1 items-center justify-center py-10">
        <ErrorMessage error={error} onRetry={() => ensureMessages(conversationId)} />
      </div>
    );
  } else if (conversationId && (status === 'loading' || status === 'idle')) {
    body = <MessagesSkeleton />;
  } else if (messages.length === 0) {
    body = <WelcomeScreen onSelectSuggestion={handleSuggestion} />;
  } else {
    body = <MessageList messages={messages} isPending={isPending} onRetry={handleRetry} onFeedback={handleFeedback} />;
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <title>{pageTitle}</title>
      {body}
      {sendError && (
        <div className="mx-auto w-full max-w-3xl px-3 sm:px-6">
          <ErrorMessage
            variant="banner"
            error={sendError}
            onRetry={handleSubmit}
            onDismiss={() => setSendError(null)}
          />
        </div>
      )}
      <ChatInput
        value={draft}
        onChange={setDraft}
        onSubmit={handleSubmit}
        onStop={handleStop}
        isGenerating={isPending}
        isBusy={Boolean(creatingText)}
        inputRef={inputRef}
      />
    </div>
  );
}
