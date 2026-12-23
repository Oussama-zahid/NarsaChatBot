import { useId, useState } from 'react';
import { Flag, ThumbsDown, ThumbsUp } from 'lucide-react';
import Button from '@/components/common/Button';
import { useToast } from '@/hooks/useToast';
import { useTranslation } from '@/hooks/useTranslation';
import { cn } from '@/utils/cn';

/** Aligné sur le Backend (FEEDBACK_COMMENT_MAX_LENGTH). */
const COMMENT_MAX_LENGTH = 1000;
const NO_FEEDBACK = { rating: null, reported: false, comment: null };

const ACTION_CLASS = cn(
  'inline-flex min-h-9 items-center gap-1.5 rounded-lg px-2 text-xs font-medium transition sm:min-h-8',
  'focus-visible:outline-2 focus-visible:outline-navy-500 disabled:cursor-not-allowed disabled:opacity-60',
);

/**
 * Avis sur une réponse : 👍 / 👎 (un second clic annule) et signalement d'une
 * réponse incorrecte, avec un commentaire facultatif. L'avis est enregistré par le
 * Backend puis affiché depuis l'état du chat (il reste visible après rechargement).
 */
export default function FeedbackBar({ messageId, feedback, onSubmit }) {
  const { t } = useTranslation();
  const toast = useToast();
  const commentId = useId();
  const current = feedback ?? NO_FEEDBACK;
  const [busy, setBusy] = useState(false);
  const [reporting, setReporting] = useState(false);
  const [comment, setComment] = useState('');

  const save = async (next, successMessage) => {
    setBusy(true);
    try {
      await onSubmit(messageId, next);
      if (successMessage) toast.success(successMessage);
      return true;
    } catch {
      toast.error(t('chat.feedback.error'));
      return false;
    } finally {
      setBusy(false);
    }
  };

  const rate = (rating) => save({ ...current, rating: current.rating === rating ? null : rating });

  const submitReport = async (event) => {
    event.preventDefault();
    if (await save({ ...current, reported: true, comment }, t('chat.feedback.reportSaved'))) {
      setReporting(false);
      setComment('');
    }
  };

  const ratingButton = (rating, Icon, labelKey) => {
    const active = current.rating === rating;
    return (
      <button
        type="button"
        onClick={() => rate(rating)}
        disabled={busy}
        aria-pressed={active}
        aria-label={t(labelKey)}
        title={t(labelKey)}
        className={cn(
          ACTION_CLASS,
          active ? 'bg-navy-50 text-navy-800' : 'text-slate-500 hover:bg-slate-100 hover:text-slate-800',
        )}
      >
        <Icon className={cn('size-4', active && 'fill-current')} aria-hidden="true" />
      </button>
    );
  };

  return (
    <>
      {ratingButton('up', ThumbsUp, 'chat.feedback.up')}
      {ratingButton('down', ThumbsDown, 'chat.feedback.down')}
      <button
        type="button"
        onClick={() => setReporting((open) => !open)}
        disabled={busy || current.reported}
        aria-expanded={reporting}
        title={t('chat.feedback.report')}
        className={cn(
          ACTION_CLASS,
          current.reported ? 'text-amber-700' : 'text-slate-500 hover:bg-slate-100 hover:text-slate-800',
        )}
      >
        <Flag className={cn('size-4', current.reported && 'fill-current')} aria-hidden="true" />
        {current.reported ? t('chat.feedback.reported') : t('chat.feedback.reportShort')}
      </button>

      {reporting && (
        <form onSubmit={submitReport} className="mt-1 basis-full space-y-2 rounded-xl border border-slate-200 bg-white p-3">
          <label htmlFor={commentId} className="block text-xs font-medium text-slate-700">
            {t('chat.feedback.commentLabel')}
          </label>
          <textarea
            id={commentId}
            value={comment}
            onChange={(event) => setComment(event.target.value)}
            maxLength={COMMENT_MAX_LENGTH}
            rows={3}
            placeholder={t('chat.feedback.commentPlaceholder')}
            className="w-full resize-y rounded-lg border border-slate-200 px-3 py-2 text-sm text-slate-800 placeholder:text-slate-400 focus-visible:outline-2 focus-visible:outline-navy-500"
          />
          <div className="flex justify-end gap-2">
            <Button variant="ghost" size="sm" onClick={() => setReporting(false)} disabled={busy}>
              {t('common.cancel')}
            </Button>
            <Button type="submit" size="sm" icon={Flag} loading={busy}>
              {t('chat.feedback.submit')}
            </Button>
          </div>
        </form>
      )}
    </>
  );
}
