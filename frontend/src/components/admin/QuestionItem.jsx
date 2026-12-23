import { ChevronDown, Flag, ThumbsDown, ThumbsUp } from 'lucide-react';
import MarkdownContent from '@/components/chat/MarkdownContent';
import SourceList from '@/components/chat/SourceList';
import { useTranslation } from '@/hooks/useTranslation';
import { cn } from '@/utils/cn';
import { formatDateTime } from '@/utils/formatDate';

const OUTCOME_STYLES = {
  answered: 'bg-emerald-50 text-emerald-800',
  not_found: 'bg-red-50 text-red-800',
  off_topic: 'bg-amber-50 text-amber-900',
  small_talk: 'bg-slate-100 text-slate-700',
};
const RATINGS = {
  up: { Icon: ThumbsUp, color: 'text-emerald-700' },
  down: { Icon: ThumbsDown, color: 'text-red-700' },
};

/** Une question d'un citoyen ; la réponse donnée, l'avis et les sources se déplient. */
export default function QuestionItem({ item }) {
  const { t, dateLocale } = useTranslation();
  const { feedback, outcome, user } = item;
  const rating = RATINGS[feedback?.rating];

  return (
    <li>
      <details className="group/question">
        <summary className="flex cursor-pointer list-none items-start gap-3 px-4 py-3.5 transition hover:bg-slate-50 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-navy-500 sm:px-5 [&::-webkit-details-marker]:hidden">
          <div className="min-w-0 flex-1">
            <p dir="auto" className="line-clamp-2 text-sm font-medium text-navy-950 group-open/question:line-clamp-none">
              {item.question}
            </p>
            <p className="mt-1 truncate text-xs text-slate-500">
              <span title={user.email}>{user.fullName}</span> · {formatDateTime(item.askedAt, dateLocale)}
            </p>
          </div>
          <div className="flex shrink-0 items-center gap-2.5">
            {feedback?.reported && (
              <span title={t('admin.satisfaction.reported')}>
                <Flag className="size-4 text-amber-700" aria-label={t('admin.satisfaction.reported')} />
              </span>
            )}
            {rating && (
              <span title={t(`admin.satisfaction.${feedback.rating}`)}>
                <rating.Icon className={cn('size-4', rating.color)} aria-label={t(`admin.satisfaction.${feedback.rating}`)} />
              </span>
            )}
            {outcome && (
              <span className={cn('hidden rounded-full px-2.5 py-0.5 text-xs font-medium sm:inline', OUTCOME_STYLES[outcome])}>
                {t(`outcomes.${outcome}`)}
              </span>
            )}
            <ChevronDown className="size-4 text-slate-400 transition-transform group-open/question:rotate-180" aria-hidden="true" />
          </div>
        </summary>

        <div className="border-t border-slate-100 bg-slate-50/60 px-4 py-4 sm:px-5">
          {feedback?.comment && (
            <p className="mb-4 rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-sm text-amber-950">
              <span className="font-medium">{t('admin.questions.comment')} </span>
              <span dir="auto">{feedback.comment}</span>
            </p>
          )}
          <div dir="auto" className="text-sm">
            <MarkdownContent content={item.answer} />
          </div>
          <SourceList sources={item.sources} />
          <p className="mt-3 text-xs text-slate-500">
            {[
              outcome && t(`outcomes.${outcome}`),
              item.model ?? t('admin.questions.extractive'),
              item.responseMs !== null && t('admin.questions.duration', { seconds: formatSeconds(item.responseMs, dateLocale) }),
            ]
              .filter(Boolean)
              .join(' · ')}
          </p>
        </div>
      </details>
    </li>
  );
}

function formatSeconds(ms, locale) {
  return new Intl.NumberFormat(locale, { maximumFractionDigits: 1 }).format(ms / 1000);
}
