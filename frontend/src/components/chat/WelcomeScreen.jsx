import { memo } from 'react';
import { CarFront, FileText, IdCard, ShieldCheck } from 'lucide-react';
import { useTranslation } from '@/hooks/useTranslation';
import SuggestedQuestions from './SuggestedQuestions';

const CAPABILITIES = [
  { key: 'license', icon: IdCard },
  { key: 'registration', icon: CarFront },
  { key: 'inspection', icon: ShieldCheck },
  { key: 'procedures', icon: FileText },
];

/** État vide : message de bienvenue, capacités et questions suggérées. */
function WelcomeScreen({ onSelectSuggestion }) {
  const { t } = useTranslation();

  return (
    <div className="scrollbar-thin min-h-0 flex-1 overflow-y-auto">
      <div className="mx-auto w-full max-w-3xl px-4 py-8 sm:px-6 sm:py-14">
        <div className="flex animate-slide-up flex-col items-center text-center">
          <div className="relative">
            <div className="absolute -inset-3 rounded-[28px] bg-navy-200/40 blur-xl" aria-hidden="true" />
            <img src="/logo.svg" alt="" width="64" height="64" className="relative size-16 rounded-[18px] shadow-lg shadow-navy-900/20" />
          </div>
          <h1 className="mt-6 text-2xl font-semibold tracking-tight text-balance text-navy-950 sm:text-3xl">
            {t('welcome.greeting')}
          </h1>
          <p className="mt-3 max-w-xl text-[15px] leading-relaxed text-pretty text-slate-600">{t('welcome.subtitle')}</p>
        </div>

        <section aria-labelledby="capabilities-title" className="mt-10 animate-slide-up [animation-delay:80ms]">
          <h2 id="capabilities-title" className="mb-3 text-xs font-semibold tracking-wider text-slate-500 uppercase">
            {t('welcome.capabilitiesTitle')}
          </h2>
          <ul className="grid grid-cols-2 gap-2.5 lg:grid-cols-4">
            {CAPABILITIES.map(({ key, icon: Icon }) => (
              <li key={key} className="rounded-xl border border-slate-200/80 bg-white/70 p-3.5 sm:p-4">
                <span className="grid size-9 place-items-center rounded-lg bg-navy-50 text-navy-700 ring-1 ring-navy-100">
                  <Icon className="size-[18px]" aria-hidden="true" />
                </span>
                <p className="mt-3 text-sm font-semibold text-navy-950">{t(`welcome.capabilities.${key}.title`)}</p>
                <p className="mt-1 text-xs leading-relaxed text-slate-500">{t(`welcome.capabilities.${key}.text`)}</p>
              </li>
            ))}
          </ul>
        </section>

        <section aria-labelledby="suggestions-title" className="mt-8 animate-slide-up [animation-delay:160ms]">
          <h2 id="suggestions-title" className="mb-3 text-xs font-semibold tracking-wider text-slate-500 uppercase">
            {t('welcome.suggestionsTitle')}
          </h2>
          <SuggestedQuestions questions={t('suggestions')} onSelect={onSelectSuggestion} />
        </section>
      </div>
    </div>
  );
}

export default memo(WelcomeScreen);
