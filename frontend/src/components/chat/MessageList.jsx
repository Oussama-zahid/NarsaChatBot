import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { ArrowDown } from 'lucide-react';
import { useTranslation } from '@/hooks/useTranslation';
import { cn } from '@/utils/cn';
import MessageBubble from './MessageBubble';
import TypingIndicator from './TypingIndicator';

const NEAR_BOTTOM_PX = 120;

/**
 * Liste des messages avec défilement automatique :
 * on suit le dernier message tant que l'utilisateur est en bas de la conversation ;
 * s'il remonte lire l'historique, on ne le déplace pas et un bouton permet de revenir en bas.
 */
export default function MessageList({ messages, isPending, onRetry, onFeedback }) {
  const { t } = useTranslation();
  const scrollRef = useRef(null);
  const stickToBottom = useRef(true);
  const [showScrollButton, setShowScrollButton] = useState(false);

  const scrollToBottom = useCallback((behavior = 'smooth') => {
    const el = scrollRef.current;
    if (el) el.scrollTo({ top: el.scrollHeight, behavior });
  }, []);

  const handleScroll = useCallback(() => {
    const el = scrollRef.current;
    if (!el) return;
    const near = el.scrollHeight - el.scrollTop - el.clientHeight < NEAR_BOTTOM_PX;
    stickToBottom.current = near;
    setShowScrollButton((prev) => (prev === !near ? prev : !near));
  }, []);

  // Position initiale : directement en bas, sans animation
  useLayoutEffect(() => {
    scrollToBottom('instant');
  }, [scrollToBottom]);

  const last = messages[messages.length - 1];
  useEffect(() => {
    // Un message envoyé par l'utilisateur ramène toujours en bas
    if (stickToBottom.current || last?.role === 'user') {
      stickToBottom.current = true;
      scrollToBottom();
    }
  }, [messages.length, last?.role, isPending, scrollToBottom]);

  return (
    <div className="relative min-h-0 flex-1">
      <div ref={scrollRef} onScroll={handleScroll} className="scrollbar-thin h-full overflow-y-auto overscroll-contain">
        <ol
          role="log"
          aria-live="polite"
          aria-relevant="additions"
          aria-label={t('chat.messagesLabel')}
          className="mx-auto flex w-full max-w-3xl flex-col gap-6 px-3 pt-6 pb-8 sm:px-6 sm:pt-8"
        >
          {messages.map((message) => (
            <MessageBubble key={message.id} message={message} onRetry={onRetry} onFeedback={onFeedback} />
          ))}
          {isPending && <TypingIndicator />}
        </ol>
      </div>

      <button
        type="button"
        onClick={() => scrollToBottom()}
        aria-label={t('chat.scrollToBottom')}
        tabIndex={showScrollButton ? 0 : -1}
        aria-hidden={!showScrollButton}
        className={cn(
          'absolute bottom-3 left-1/2 grid size-10 -translate-x-1/2 place-items-center rounded-full border border-slate-200 bg-white text-slate-600 shadow-lg shadow-navy-950/10 transition-all duration-200 hover:text-navy-800',
          'focus-visible:outline-2 focus-visible:outline-navy-500',
          showScrollButton ? 'translate-y-0 opacity-100' : 'pointer-events-none translate-y-2 opacity-0',
        )}
      >
        <ArrowDown className="size-4" aria-hidden="true" />
      </button>
    </div>
  );
}
