import { memo, useId, useState } from 'react';
import { Clock } from 'lucide-react';
import ErrorMessage from '@/components/common/ErrorMessage';
import { useTranslation } from '@/hooks/useTranslation';
import { cn } from '@/utils/cn';
import { formatFullDate, formatTime } from '@/utils/formatDate';
import AnswerTrace from './AnswerTrace';
import AssistantAvatar from './AssistantAvatar';
import CopyButton from './CopyButton';
import FeedbackBar from './FeedbackBar';
import MarkdownContent from './MarkdownContent';
import SourceList from './SourceList';

/** Au-delà, les longs messages utilisateur sont repliés. */
const COLLAPSE_AFTER = 600;

function Timestamp({ value, className }) {
  const { dateLocale } = useTranslation();
  return (
    <time dateTime={value} title={formatFullDate(value, dateLocale)} className={cn('tabular-nums', className)}>
      {formatTime(value, dateLocale)}
    </time>
  );
}

function UserMessage({ message, onRetry }) {
  const { t } = useTranslation();
  const contentId = useId();
  const isLong = message.content.length > COLLAPSE_AFTER;
  const [expanded, setExpanded] = useState(false);
  const failed = message.status === 'error';
  const sending = message.status === 'sending';

  return (
    <li className="flex animate-slide-up justify-end">
      <div className="flex max-w-[88%] flex-col items-end gap-1.5 sm:max-w-[78%]">
        <span className="sr-only">{t('chat.you')} :</span>
        <div
          id={contentId}
          className={cn(
            'rounded-2xl rounded-ee-md bg-navy-800 px-4 py-2.5 text-[15px] leading-relaxed whitespace-pre-wrap text-white shadow-sm shadow-navy-900/10',
            '[overflow-wrap:anywhere]',
            failed && 'bg-navy-800/75 ring-2 ring-red-300',
          )}
        >
          {isLong && !expanded ? `${message.content.slice(0, COLLAPSE_AFTER).trimEnd()}…` : message.content}
        </div>

        <div className="flex items-center gap-2 px-1 text-[11px] text-slate-400">
          {isLong && (
            <button
              type="button"
              onClick={() => setExpanded((v) => !v)}
              aria-expanded={expanded}
              aria-controls={contentId}
              className="font-medium text-navy-700 hover:underline"
            >
              {expanded ? t('chat.showLess') : t('chat.showMore')}
            </button>
          )}
          {sending ? (
            <span className="inline-flex items-center gap-1">
              <Clock className="size-3" aria-hidden="true" />
              {t('chat.sending')}
            </span>
          ) : (
            <Timestamp value={message.createdAt} />
          )}
        </div>

        {failed && <ErrorMessage variant="inline" error={message.error} onRetry={() => onRetry?.(message.id)} />}
      </div>
    </li>
  );
}

function AssistantMessage({ message, onFeedback }) {
  const { t } = useTranslation();
  return (
    <li className="flex animate-slide-up gap-3">
      <AssistantAvatar className="mt-0.5 hidden sm:block" />
      <div className="min-w-0 flex-1">
        <div className="mb-1.5 flex items-center gap-2 px-1 text-xs">
          <AssistantAvatar className="size-5 rounded-[6px] sm:hidden" />
          <span className="font-semibold text-navy-950">{t('chat.assistant')}</span>
          <Timestamp value={message.createdAt} className="text-slate-400" />
        </div>
        <div className="rounded-2xl rounded-ss-md border border-slate-200/80 bg-white px-4 py-3.5 shadow-xs sm:px-5 sm:py-4">
          <MarkdownContent content={message.content} />
          <SourceList sources={message.sources} />
          <AnswerTrace trace={message.trace} />
        </div>
        <div className="mt-1 flex flex-wrap items-center gap-1 px-0.5">
          <CopyButton text={message.content} />
          {onFeedback && <FeedbackBar messageId={message.id} feedback={message.feedback} onSubmit={onFeedback} />}
        </div>
      </div>
    </li>
  );
}

/** Bulle de message (utilisateur ou assistant). Mémoïsée : seul le message modifié se re-rend. */
function MessageBubble({ message, onRetry, onFeedback }) {
  return message.role === 'user' ? (
    <UserMessage message={message} onRetry={onRetry} />
  ) : (
    <AssistantMessage message={message} onFeedback={onFeedback} />
  );
}

export default memo(MessageBubble);
