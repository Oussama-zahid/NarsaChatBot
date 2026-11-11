import { useTranslation } from '@/hooks/useTranslation';
import { cn } from '@/utils/cn';

/** Logo + nom de l'application. tone="dark" pour un fond sombre. */
export default function Brand({ tone = 'light', showTagline = true, className }) {
  const { t } = useTranslation();
  const dark = tone === 'dark';
  return (
    <div className={cn('flex min-w-0 items-center gap-3', className)}>
      <img src="/logo.svg" alt="" width="36" height="36" className="size-9 shrink-0 rounded-[10px] shadow-sm" />
      <div className="min-w-0 leading-tight">
        <p className={cn('truncate text-[15px] font-semibold tracking-tight', dark ? 'text-white' : 'text-navy-950')}>
          {t('app.name')}
        </p>
        {showTagline && (
          <p className={cn('truncate text-xs', dark ? 'text-navy-300' : 'text-slate-500')}>{t('app.tagline')}</p>
        )}
      </div>
    </div>
  );
}
