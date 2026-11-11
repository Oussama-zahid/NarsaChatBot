import { FlaskConical } from 'lucide-react';
import { useTranslation } from '@/hooks/useTranslation';
import { isMockMode } from '@/services/conversationService';
import { cn } from '@/utils/cn';

/** Badge « Mode démo » affiché lorsque les données sont simulées. */
export default function ModeBadge({ className }) {
  const { t } = useTranslation();
  if (!isMockMode) return null;
  return (
    <span
      title={t('app.demoModeHint')}
      className={cn(
        'inline-flex items-center gap-1.5 rounded-full whitespace-nowrap border border-amber-200 bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-800',
        className,
      )}
    >
      <FlaskConical className="size-3.5" aria-hidden="true" />
      {t('app.demoMode')}
      <span className="sr-only"> — {t('app.demoModeHint')}</span>
    </span>
  );
}
