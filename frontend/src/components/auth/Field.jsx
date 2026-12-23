import { useId, useState } from 'react';
import { Eye, EyeOff } from 'lucide-react';
import { useTranslation } from '@/hooks/useTranslation';
import { cn } from '@/utils/cn';

/** Champ de formulaire avec libellé, aide et erreur reliées pour les lecteurs d'écran. */
export default function Field({ label, hint, error, type = 'text', ...props }) {
  const { t } = useTranslation();
  const id = useId();
  const [visible, setVisible] = useState(false);
  const isPassword = type === 'password';
  const message = error ?? hint;
  const Icon = visible ? EyeOff : Eye;

  return (
    <div>
      <label htmlFor={id} className="block text-sm font-medium text-slate-700">
        {label}
      </label>
      <div className="relative mt-1.5">
        <input
          id={id}
          type={isPassword && visible ? 'text' : type}
          aria-invalid={Boolean(error)}
          aria-describedby={message ? `${id}-message` : undefined}
          className={cn(
            'h-11 w-full rounded-xl border bg-white px-3.5 text-base text-slate-900 transition placeholder:text-slate-400 sm:text-sm',
            'focus:outline-2 focus:outline-offset-1 focus:outline-navy-500',
            isPassword && 'pe-12',
            error ? 'border-red-400' : 'border-slate-300 hover:border-slate-400',
          )}
          {...props}
        />
        {isPassword && (
          <button
            type="button"
            onClick={() => setVisible((v) => !v)}
            aria-label={t(visible ? 'auth.hidePassword' : 'auth.showPassword')}
            className="absolute end-1 top-1 grid size-9 place-items-center rounded-lg text-slate-500 hover:bg-slate-100 focus-visible:outline-2 focus-visible:outline-navy-500"
          >
            <Icon className="size-[18px]" aria-hidden="true" />
          </button>
        )}
      </div>
      {message && (
        <p id={`${id}-message`} className={cn('mt-1.5 text-xs', error ? 'text-red-700' : 'text-slate-500')}>
          {message}
        </p>
      )}
    </div>
  );
}
