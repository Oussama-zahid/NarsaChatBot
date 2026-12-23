import { useState } from 'react';
import { Link, useLocation } from 'react-router';
import { CircleAlert, Clock, MessagesSquare, ShieldCheck, ShieldUser, ThumbsUp, UserRound } from 'lucide-react';
import Field from '@/components/auth/Field';
import Brand from '@/components/common/Brand';
import Button from '@/components/common/Button';
import ModeBadge from '@/components/common/ModeBadge';
import { useSession } from '@/hooks/useSession';
import { useTranslation } from '@/hooks/useTranslation';
import { authService } from '@/services/authService';
import { toApiError } from '@/services/errors';
import { PASSWORD_MAX_LENGTH, validateAuthForm } from '@/utils/authForm';
import { cn } from '@/utils/cn';

const EMPTY_FORM = { fullName: '', email: '', password: '', role: 'citizen', adminCode: '' };
const ROLES = [
  { role: 'citizen', Icon: UserRound },
  { role: 'admin', Icon: ShieldUser },
];
const HIGHLIGHTS = [
  { key: 'answers', Icon: MessagesSquare },
  { key: 'history', Icon: ShieldCheck },
  { key: 'feedback', Icon: ThumbsUp },
];

/** Connexion (mode « login ») et inscription (mode « register ») des citoyens et des administrateurs. */
export default function AuthPage({ mode }) {
  const { t } = useTranslation();
  const { endedBy } = useSession();
  const { state } = useLocation();
  const [form, setForm] = useState(EMPTY_FORM);
  const [fieldErrors, setFieldErrors] = useState({});
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const isRegister = mode === 'register';

  const bind = (name) => ({
    value: form[name],
    onChange: (event) => {
      setForm((previous) => ({ ...previous, [name]: event.target.value }));
      setFieldErrors((previous) => ({ ...previous, [name]: undefined }));
    },
    error: fieldErrors[name] && t(`auth.fieldErrors.${fieldErrors[name]}`),
  });

  const submit = async (event) => {
    event.preventDefault();
    const invalid = validateAuthForm(mode, form);
    setFieldErrors(invalid);
    setError(null);
    if (Object.keys(invalid).length > 0) return;
    setBusy(true);
    try {
      // La session ouverte, GuestOnly redirige vers l'espace du compte
      await (isRegister ? authService.register(form) : authService.login(form));
    } catch (err) {
      setError(toApiError(err));
      setBusy(false);
    }
  };

  const switchMode = () => {
    setFieldErrors({});
    setError(null);
  };

  /** Le code du Backend est plus précis que le statut HTTP ; à défaut, message général. */
  const errorText = () => {
    const key = `auth.errors.${error.serverCode}`;
    const text = t(key);
    return text === key ? t(`errors.${error.code}`) : text;
  };

  return (
    <div className="flex min-h-dvh bg-slate-50">
      <title>{`${t(`auth.${mode}.title`)} · ${t('app.name')}`}</title>

      <aside className="hidden w-[44%] max-w-xl flex-col justify-between bg-navy-950 p-10 text-navy-100 lg:flex xl:p-14">
        <Brand tone="dark" />
        <div>
          <p className="text-3xl leading-tight font-semibold tracking-tight text-white">{t('auth.pitch')}</p>
          <ul className="mt-8 space-y-5">
            {HIGHLIGHTS.map(({ key, Icon }) => (
              <li key={key} className="flex items-start gap-3.5">
                <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-white/10 text-white">
                  <Icon className="size-[18px]" aria-hidden="true" />
                </span>
                <p className="pt-1.5 text-sm leading-relaxed">{t(`auth.highlights.${key}`)}</p>
              </li>
            ))}
          </ul>
        </div>
        <p className="text-xs text-navy-300">{t('chat.disclaimer')}</p>
      </aside>

      <main className="flex flex-1 flex-col items-center justify-center px-5 py-10 sm:px-8">
        <div className="w-full max-w-md">
          <div className="mb-8 flex items-center justify-between gap-3 lg:justify-end">
            <Brand className="lg:hidden" />
            <ModeBadge />
          </div>

          <h1 className="text-2xl font-semibold tracking-tight text-navy-950">{t(`auth.${mode}.title`)}</h1>
          <p className="mt-1.5 text-sm text-slate-600">{t(`auth.${mode}.subtitle`)}</p>

          {endedBy === 'expired' && !error && (
            <p role="status" className="mt-5 flex items-center gap-2.5 rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-sm text-amber-900">
              <Clock className="size-4 shrink-0" aria-hidden="true" />
              {t('auth.expired')}
            </p>
          )}

          <form onSubmit={submit} noValidate className="mt-6 space-y-4">
            {isRegister && (
              <fieldset>
                <legend className="text-sm font-medium text-slate-700">{t('auth.roleLabel')}</legend>
                <div className="mt-1.5 grid grid-cols-2 gap-3">
                  {ROLES.map(({ role, Icon }) => (
                    <label
                      key={role}
                      className={cn(
                        'flex cursor-pointer items-center gap-2.5 rounded-xl border bg-white p-3 text-sm font-medium transition',
                        'has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-navy-500',
                        form.role === role
                          ? 'border-navy-700 bg-navy-50 text-navy-900 ring-1 ring-navy-700'
                          : 'border-slate-300 text-slate-600 hover:border-slate-400',
                      )}
                    >
                      <input
                        type="radio"
                        name="role"
                        value={role}
                        checked={form.role === role}
                        onChange={() => setForm((previous) => ({ ...previous, role }))}
                        className="sr-only"
                      />
                      <Icon className="size-[18px] shrink-0" aria-hidden="true" />
                      {t(`roles.${role}`)}
                    </label>
                  ))}
                </div>
              </fieldset>
            )}

            {isRegister && (
              <Field label={t('auth.fullName')} name="name" autoComplete="name" maxLength={100} {...bind('fullName')} />
            )}
            <Field
              label={t('auth.email')}
              type="email"
              name="email"
              autoComplete="email"
              maxLength={254}
              placeholder="nom@exemple.ma"
              {...bind('email')}
            />
            <Field
              label={t('auth.password')}
              type="password"
              name="password"
              autoComplete={isRegister ? 'new-password' : 'current-password'}
              maxLength={PASSWORD_MAX_LENGTH}
              hint={isRegister ? t('auth.passwordHint') : undefined}
              {...bind('password')}
            />
            {isRegister && form.role === 'admin' && (
              <Field
                label={t('auth.adminCode')}
                type="password"
                name="admin-code"
                autoComplete="off"
                maxLength={200}
                hint={t('auth.adminCodeHint')}
                {...bind('adminCode')}
              />
            )}

            {error && (
              <p role="alert" className="flex items-start gap-2.5 rounded-xl border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-red-800">
                <CircleAlert className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
                {errorText()}
              </p>
            )}

            <Button type="submit" size="lg" loading={busy} className="w-full">
              {t(`auth.${mode}.submit`)}
            </Button>
          </form>

          <p className="mt-6 text-center text-sm text-slate-600">
            {t(`auth.${mode}.switchText`)}{' '}
            <Link
              to={isRegister ? '/connexion' : '/inscription'}
              state={state}
              onClick={switchMode}
              className="font-medium text-navy-700 underline underline-offset-2 hover:text-navy-900"
            >
              {t(`auth.${mode}.switchLink`)}
            </Link>
          </p>
        </div>
      </main>
    </div>
  );
}
