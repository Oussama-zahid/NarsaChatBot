import { useId, useLayoutEffect } from 'react';
import { ArrowUp, Square } from 'lucide-react';
import { Spinner } from '@/components/common/Loader';
import { MAX_MESSAGE_LENGTH } from '@/config/env';
import { useTranslation } from '@/hooks/useTranslation';
import { cn } from '@/utils/cn';

const MAX_HEIGHT_PX = 200;

/**
 * Zone de saisie.
 * - Entrée : envoyer · Maj + Entrée : nouvelle ligne (compatible saisie IME)
 * - hauteur automatique, limite de caractères
 * - pendant la génération, le bouton d'envoi devient « Arrêter »
 */
export default function ChatInput({ value, onChange, onSubmit, onStop, isGenerating, isBusy, inputRef }) {
  const { t } = useTranslation();
  const hintId = useId();
  const inputId = useId();

  const trimmed = value.trim();
  const canSend = trimmed.length > 0 && !isGenerating && !isBusy;
  const showCounter = value.length > MAX_MESSAGE_LENGTH * 0.8;

  // Hauteur automatique
  useLayoutEffect(() => {
    const el = inputRef.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${Math.min(el.scrollHeight, MAX_HEIGHT_PX)}px`;
  }, [value, inputRef]);

  const submit = (e) => {
    e?.preventDefault();
    if (canSend) onSubmit();
  };

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      submit();
    }
  };

  return (
    <div className="shrink-0 bg-gradient-to-t from-slate-50 via-slate-50 to-slate-50/0 px-3 pt-2 pb-[max(0.75rem,env(safe-area-inset-bottom))] sm:px-6 sm:pb-5">
      <form onSubmit={submit} className="mx-auto w-full max-w-3xl">
        <div
          className={cn(
            'flex items-end gap-2 rounded-2xl border border-slate-200 bg-white p-2 shadow-lg shadow-navy-950/[0.06] transition',
            'focus-within:border-navy-300 focus-within:ring-4 focus-within:ring-navy-100',
          )}
        >
          <label htmlFor={inputId} className="sr-only">
            {t('chat.inputLabel')}
          </label>
          <textarea
            ref={inputRef}
            id={inputId}
            rows={1}
            value={value}
            onChange={(e) => onChange(e.target.value)}
            onKeyDown={handleKeyDown}
            maxLength={MAX_MESSAGE_LENGTH}
            placeholder={t('chat.inputPlaceholder')}
            aria-describedby={hintId}
            enterKeyHint="send"
            className="scrollbar-thin max-h-[200px] min-h-11 flex-1 resize-none bg-transparent px-2.5 py-2.5 text-base leading-6 text-slate-800 placeholder:text-slate-400 focus:outline-none sm:text-[15px]"
          />

          {isGenerating ? (
            <button
              type="button"
              onClick={onStop}
              aria-label={t('chat.stop')}
              title={t('chat.stop')}
              className="grid size-11 shrink-0 place-items-center rounded-xl bg-slate-900 text-white transition hover:bg-slate-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-navy-500 sm:size-10"
            >
              <Square className="size-3.5 fill-current" aria-hidden="true" />
            </button>
          ) : (
            <button
              type="submit"
              disabled={!canSend}
              aria-label={isBusy ? t('chat.sending') : t('chat.send')}
              title={t('chat.send')}
              className="grid size-11 shrink-0 place-items-center rounded-xl bg-navy-800 text-white shadow-sm transition hover:bg-navy-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-navy-500 disabled:bg-slate-200 disabled:text-slate-400 disabled:shadow-none sm:size-10"
            >
              {isBusy ? <Spinner className="size-4" /> : <ArrowUp className="size-[18px]" aria-hidden="true" />}
            </button>
          )}
        </div>

        <div id={hintId} className="mt-2 flex items-start justify-between gap-3 px-1 text-[11px] leading-snug text-slate-500">
          <p>
            <span className="hidden sm:inline">{t('chat.hint')} · </span>
            {t('chat.disclaimer')}
          </p>
          {showCounter && (
            <span
              className={cn('shrink-0 tabular-nums', value.length >= MAX_MESSAGE_LENGTH && 'font-medium text-red-600')}
            >
              {t('chat.charCount', { count: value.length, max: MAX_MESSAGE_LENGTH })}
            </span>
          )}
        </div>
      </form>
    </div>
  );
}
