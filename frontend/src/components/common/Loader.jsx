import { LoaderCircle } from 'lucide-react';
import { cn } from '@/utils/cn';

/** Icône de chargement décorative (le libellé est porté par le parent). */
export function Spinner({ className }) {
  return <LoaderCircle className={cn('animate-spin', className)} aria-hidden="true" />;
}

/** Bloc gris animé pour les états de chargement. */
export function Skeleton({ className, style }) {
  return <div className={cn('animate-pulse rounded-lg bg-slate-200/80', className)} style={style} aria-hidden="true" />;
}

/** Indicateur de chargement accessible, avec libellé optionnel visible. */
export default function Loader({ label, showLabel = false, className, size = 'md' }) {
  return (
    <div role="status" className={cn('flex items-center justify-center gap-2.5 text-slate-500', className)}>
      <Spinner className={size === 'lg' ? 'size-7 text-navy-600' : 'size-5 text-navy-600'} />
      <span className={showLabel ? 'text-sm' : 'sr-only'}>{label}</span>
    </div>
  );
}
