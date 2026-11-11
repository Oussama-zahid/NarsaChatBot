import { CircleAlert, RotateCcw, ServerCrash, Clock, WifiOff, X } from 'lucide-react';
import { useTranslation } from '@/hooks/useTranslation';
import { ERROR_CODES } from '@/services/errors';
import { cn } from '@/utils/cn';
import Button from './Button';

const ICONS = {
  [ERROR_CODES.NETWORK]: WifiOff,
  [ERROR_CODES.OFFLINE]: WifiOff,
  [ERROR_CODES.TIMEOUT]: Clock,
  [ERROR_CODES.SERVER]: ServerCrash,
};

/** Message d'erreur lisible à partir d'une ApiError, d'un code ou d'un texte. */
function useErrorText(error) {
  const { t } = useTranslation();
  if (!error) return '';
  if (typeof error === 'string') return error;
  return t(`errors.${error.code ?? ERROR_CODES.UNKNOWN}`);
}

/**
 * Affichage d'erreur.
 * variant : « card » (bloc centré), « banner » (bandeau), « inline » (sous un message).
 */
export default function ErrorMessage({
  error,
  title,
  onRetry,
  onDismiss,
  variant = 'card',
  className,
  children,
}) {
  const { t } = useTranslation();
  const text = useErrorText(error);
  const Icon = ICONS[error?.code] ?? CircleAlert;
  const canRetry = onRetry && error?.retryable !== false;

  if (variant === 'inline') {
    const isCanceled = error?.code === ERROR_CODES.CANCELED;
    return (
      <div
        role="alert"
        className={cn('flex flex-wrap items-center justify-end gap-x-2 gap-y-1 text-xs', className)}
      >
        <span className={cn('inline-flex items-center gap-1.5', isCanceled ? 'text-slate-500' : 'text-red-700')}>
          <Icon className="size-3.5 shrink-0" aria-hidden="true" />
          {text}
        </span>
        {canRetry && (
          <button
            type="button"
            onClick={onRetry}
            className="inline-flex min-h-8 items-center gap-1 rounded-lg px-2 font-medium text-navy-700 transition hover:bg-navy-50 focus-visible:outline-2 focus-visible:outline-navy-500"
          >
            <RotateCcw className="size-3.5" aria-hidden="true" />
            {t('chat.retry')}
          </button>
        )}
      </div>
    );
  }

  if (variant === 'banner') {
    return (
      <div
        role="alert"
        className={cn(
          'flex animate-slide-up items-start gap-3 rounded-xl border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-red-800',
          className,
        )}
      >
        <Icon className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
        <p className="min-w-0 flex-1">{text}</p>
        {canRetry && (
          <button type="button" onClick={onRetry} className="font-medium underline underline-offset-2">
            {t('chat.retry')}
          </button>
        )}
        {onDismiss && (
          <button
            type="button"
            onClick={onDismiss}
            aria-label={t('common.close')}
            className="-m-1 grid size-7 place-items-center rounded-md hover:bg-red-100"
          >
            <X className="size-4" aria-hidden="true" />
          </button>
        )}
      </div>
    );
  }

  return (
    <div role="alert" className={cn('mx-auto flex max-w-md flex-col items-center px-6 text-center', className)}>
      <div className="grid size-14 place-items-center rounded-2xl bg-red-50 text-red-600 ring-8 ring-red-50/50">
        <Icon className="size-6" aria-hidden="true" />
      </div>
      <h2 className="mt-5 text-lg font-semibold text-navy-950">{title ?? t('errors.title')}</h2>
      <p className="mt-2 text-sm leading-relaxed text-slate-600">{text}</p>
      {(canRetry || children) && (
        <div className="mt-6 flex flex-wrap justify-center gap-3">
          {canRetry && (
            <Button variant="secondary" icon={RotateCcw} onClick={onRetry}>
              {t('chat.retry')}
            </Button>
          )}
          {children}
        </div>
      )}
    </div>
  );
}
