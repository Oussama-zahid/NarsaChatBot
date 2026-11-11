import { Check, CircleAlert, Copy } from 'lucide-react';
import { useCopyToClipboard } from '@/hooks/useCopyToClipboard';
import { useTranslation } from '@/hooks/useTranslation';
import { cn } from '@/utils/cn';

/** Bouton « Copier » avec retour visuel (succès / échec). */
export default function CopyButton({ text, className }) {
  const { t } = useTranslation();
  const [status, copy] = useCopyToClipboard();
  const Icon = status === 'copied' ? Check : status === 'error' ? CircleAlert : Copy;
  const label = status === 'copied' ? t('chat.copied') : status === 'error' ? t('chat.copyError') : t('chat.copy');

  return (
    <button
      type="button"
      onClick={() => copy(text)}
      aria-label={label}
      title={label}
      className={cn(
        'inline-flex min-h-9 items-center gap-1.5 rounded-lg px-2 text-xs font-medium transition sm:min-h-8',
        'focus-visible:outline-2 focus-visible:outline-navy-500',
        status === 'copied' ? 'text-emerald-700' : status === 'error' ? 'text-red-600' : 'text-slate-500 hover:bg-slate-100 hover:text-slate-800',
        className,
      )}
    >
      <Icon className="size-4" aria-hidden="true" />
      <span aria-live="polite">{status === 'copied' ? t('chat.copied') : null}</span>
    </button>
  );
}
