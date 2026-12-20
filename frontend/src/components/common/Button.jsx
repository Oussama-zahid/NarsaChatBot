import { cn } from '@/utils/cn';
import { Spinner } from './Loader';

const VARIANTS = {
  primary: 'bg-navy-800 text-white shadow-sm hover:bg-navy-700 active:bg-navy-900',
  secondary: 'border border-slate-200 bg-white text-slate-700 shadow-xs hover:border-slate-300 hover:bg-slate-50',
  ghost: 'text-slate-600 hover:bg-slate-100 hover:text-slate-900',
  subtle: 'bg-navy-50 text-navy-800 hover:bg-navy-100',
  danger: 'bg-red-600 text-white shadow-sm hover:bg-red-700 active:bg-red-800',
  // Pour fond sombre (sidebar)
  light: 'bg-white text-navy-900 shadow-sm hover:bg-navy-50',
  'ghost-dark': 'text-navy-200 hover:bg-white/10 hover:text-white',
};

const SIZES = {
  sm: 'h-9 gap-1.5 px-3 text-sm',
  md: 'h-11 gap-2 px-4 text-sm sm:h-10',
  lg: 'h-12 gap-2 px-5 text-base',
  icon: 'size-11 sm:size-10',
  'icon-sm': 'size-9 sm:size-8',
};

/**
 * Bouton réutilisable.
 * <Button variant="primary" icon={Plus} loading={busy}>Texte</Button>
 * Bouton icône seul : fournir obligatoirement aria-label.
 */
export default function Button({
  variant = 'primary',
  size = 'md',
  icon: Icon,
  loading = false,
  disabled = false,
  type = 'button',
  className,
  children,
  ref,
  ...props
}) {
  return (
    <button
      ref={ref}
      type={type}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      className={cn(
        'inline-flex shrink-0 items-center justify-center rounded-xl font-medium whitespace-nowrap transition-all duration-150 select-none',
        'focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-navy-500',
        'disabled:pointer-events-none disabled:opacity-45',
        VARIANTS[variant],
        SIZES[size],
        className,
      )}
      {...props}
    >
      {loading ? (
        <Spinner className="size-4" />
      ) : (
        Icon && <Icon className={cn('shrink-0', size === 'lg' ? 'size-5' : 'size-[18px]')} aria-hidden="true" />
      )}
      {children}
    </button>
  );
}
