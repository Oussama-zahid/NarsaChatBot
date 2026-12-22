import { memo } from 'react';
import { Activity, ChevronDown } from 'lucide-react';
import { useTranslation } from '@/hooks/useTranslation';

const formatMs = (ms) => (ms === null ? '—' : ms < 10 ? ms.toFixed(1) : String(Math.round(ms)));
const formatScore = (score) => (score === null ? '—' : score.toFixed(2));

/**
 * Ce que l'AI Engine a réellement fait pour produire la réponse (dépliable).
 * Tout vient de la trace renvoyée par le serveur : étapes exécutées et durées
 * mesurées. Sans trace (mode démo, ancienne réponse), rien n'est affiché.
 */
function AnswerTrace({ trace }) {
  const { t } = useTranslation();
  if (!trace?.steps?.length) return null;

  /** Libellé traduit, ou valeur brute si la clé est inconnue. */
  const label = (key, fallback) => {
    const text = t(key);
    return text === key ? fallback : text;
  };

  return (
    <details className="group/trace mt-3 rounded-xl border border-slate-200 bg-slate-50/60">
      <summary className="flex min-h-10 cursor-pointer list-none items-center gap-2 rounded-xl px-3 py-2 text-xs font-medium text-slate-600 transition hover:text-navy-800 focus-visible:outline-2 focus-visible:outline-navy-500 [&::-webkit-details-marker]:hidden">
        <Activity className="size-4 text-navy-500" aria-hidden="true" />
        {t('chat.trace.title')}
        <span className="ms-auto text-slate-400 tabular-nums">
          {t('chat.trace.duration', { ms: formatMs(trace.totalMs) })}
        </span>
        <ChevronDown className="size-4 transition-transform group-open/trace:rotate-180" aria-hidden="true" />
      </summary>

      <div className="space-y-3 px-3 pb-3 text-xs leading-relaxed text-slate-600">
        <p className="font-medium text-slate-800">{label(`chat.trace.outcomes.${trace.outcome}`, trace.outcome ?? '')}</p>

        {trace.searchQuery && (
          <div>
            <p className="font-medium text-slate-700">{t('chat.trace.searched')}</p>
            <p className="mt-0.5 rounded-lg bg-white px-2.5 py-1.5 ring-1 ring-slate-200 [overflow-wrap:anywhere]">
              « {trace.searchQuery} »
            </p>
            {trace.rewritten && <p className="mt-1 text-slate-500">{t('chat.trace.rewritten')}</p>}
          </div>
        )}

        <p>
          <span className="font-medium text-slate-700">{t('chat.trace.themes')} : </span>
          {trace.themes.length ? trace.themes.join(', ') : t('chat.trace.noThemes')}
        </p>

        <div>
          <p className="font-medium text-slate-700">{t('chat.trace.steps')}</p>
          <ol className="mt-1 space-y-0.5">
            {trace.steps.map((step, index) => (
              <li key={`${step.name}-${index}`} className="flex justify-between gap-3">
                <span>
                  {index + 1}. {label(`chat.trace.stepNames.${step.name}`, step.name)}
                </span>
                <span className="text-slate-500 tabular-nums">
                  {t('chat.trace.duration', { ms: formatMs(step.durationMs) })}
                </span>
              </li>
            ))}
          </ol>
        </div>

        {trace.retrieved > 0 && (
          <div>
            <p className="font-medium text-slate-700">
              {t('chat.trace.passages', {
                retrieved: trace.retrieved,
                kept: trace.aboveThreshold ?? '—',
                threshold: formatScore(trace.minScore),
              })}
            </p>
            <ul className="mt-1 space-y-1">
              {trace.passages.map((passage, index) => (
                <li key={`${passage.document}-${passage.section}-${index}`} className="flex items-baseline gap-3">
                  <span className="min-w-0 flex-1 [overflow-wrap:anywhere]">
                    {passage.document}
                    {passage.section && <span className="text-slate-500"> — {passage.section}</span>}
                    {passage.cited && (
                      <span className="ms-1.5 rounded bg-emerald-50 px-1.5 py-px text-[11px] font-medium text-emerald-700 ring-1 ring-emerald-200">
                        {t('chat.trace.cited')}
                      </span>
                    )}
                  </span>
                  <span
                    className="shrink-0 text-slate-500 tabular-nums"
                    title={t('chat.trace.score', { score: formatScore(passage.score) })}
                  >
                    {formatScore(passage.score)}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )}

        {trace.outcome === 'answered' && trace.answerMode && (
          <p>
            {trace.answerMode === 'generative' && trace.model
              ? t('chat.trace.answerMode.generativeModel', { model: trace.model })
              : label(`chat.trace.answerMode.${trace.answerMode}`, trace.answerMode)}
          </p>
        )}
        {trace.requestId && (
          <p className="font-mono text-[11px] text-slate-400 [overflow-wrap:anywhere]">
            {t('chat.trace.requestId', { id: trace.requestId })}
          </p>
        )}
      </div>
    </details>
  );
}

export default memo(AnswerTrace);
