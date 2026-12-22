import { useState } from 'react';
import { useTranslation } from '@/hooks/useTranslation';
import { labelIndexes, niceTicks, parseDay } from '@/utils/chart';
import { cn } from '@/utils/cn';

/**
 * Questions par jour, en colonnes. Le détail d'un jour s'affiche au survol, ou au clavier avec
 * les flèches ; toutes les valeurs sont aussi dans le tableau dépliable sous le graphique.
 */
export default function DayChart({ days }) {
  const { t, dateLocale } = useTranslation();
  const [active, setActive] = useState(null);

  const ticks = niceTicks(Math.max(...days.map((d) => d.questions)));
  const top = ticks.at(-1);
  const labels = new Set(labelIndexes(days.length));
  const short = new Intl.DateTimeFormat(dateLocale, { day: 'numeric', month: 'short' });
  const long = new Intl.DateTimeFormat(dateLocale, { weekday: 'long', day: 'numeric', month: 'long' });
  const total = days.reduce((sum, d) => sum + d.questions, 0);

  const onKeyDown = (event) => {
    const move = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
    if (!move) return;
    event.preventDefault();
    setActive((index) => Math.min(days.length - 1, Math.max(0, (index ?? days.length - 1) + (index === null ? 0 : move))));
  };

  return (
    <>
      <div
        role="img"
        tabIndex={0}
        aria-label={t('admin.overview.perDayLabel', { total, days: days.length })}
        onKeyDown={onKeyDown}
        onBlur={() => setActive(null)}
        onPointerLeave={() => setActive(null)}
        className="rounded-lg focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-navy-500"
      >
        <div className="flex gap-2">
          <div className="relative h-48 w-7 shrink-0 text-end text-[11px] text-slate-500 tabular-nums">
            {ticks.map((tick) => (
              <span key={tick} className="absolute end-0 translate-y-1/2" style={{ bottom: `${(tick / top) * 100}%` }}>
                {tick}
              </span>
            ))}
          </div>
          <div className="relative h-48 min-w-0 flex-1">
            {ticks.map((tick) => (
              <div
                key={tick}
                className={cn('absolute inset-x-0 h-px', tick === 0 ? 'bg-slate-300' : 'bg-slate-100')}
                style={{ bottom: `${(tick / top) * 100}%` }}
              />
            ))}
            <div className="absolute inset-0 flex">
              {days.map((entry, index) => (
                <div
                  key={entry.day}
                  onPointerEnter={() => setActive(index)}
                  className="relative flex h-full min-w-0 flex-1 items-end justify-center px-px"
                >
                  <div
                    className={cn('w-full max-w-6 rounded-t-[4px] transition-colors', active === index ? 'bg-navy-900' : 'bg-chart')}
                    style={{ height: `${(entry.questions / top) * 100}%` }}
                  />
                  {active === index && <DayTooltip entry={entry} date={long} position={index / days.length} />}
                </div>
              ))}
            </div>
          </div>
        </div>
        <div className="mt-1.5 flex ps-9 text-[11px] text-slate-500" aria-hidden="true">
          {days.map((entry, index) => (
            <span key={entry.day} className="relative h-4 min-w-0 flex-1">
              {labels.has(index) && (
                <span
                  className={cn(
                    'absolute whitespace-nowrap',
                    index === days.length - 1 ? 'end-0' : 'start-1/2 -translate-x-1/2',
                  )}
                >
                  {short.format(parseDay(entry.day))}
                </span>
              )}
            </span>
          ))}
        </div>
      </div>

      <details className="mt-3 text-sm">
        <summary className="cursor-pointer text-xs font-medium text-navy-700 hover:underline">
          {t('admin.overview.showTable')}
        </summary>
        <div className="mt-2 max-h-64 overflow-y-auto">
          <table className="w-full text-start text-xs tabular-nums">
            <thead className="sticky top-0 bg-white text-slate-500">
              <tr>
                <th className="py-1.5 text-start font-medium">{t('admin.overview.day')}</th>
                <th className="py-1.5 text-end font-medium">{t('admin.overview.questions')}</th>
                <th className="py-1.5 text-end font-medium">{t('outcomes.not_found')}</th>
              </tr>
            </thead>
            <tbody>
              {days.toReversed().map((entry) => (
                <tr key={entry.day} className="border-t border-slate-100">
                  <td className="py-1.5">{long.format(parseDay(entry.day))}</td>
                  <td className="py-1.5 text-end">{entry.questions}</td>
                  <td className="py-1.5 text-end">{entry.notFound}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </>
  );
}

/** Bulle du jour survolé, alignée pour ne pas sortir du graphique. */
function DayTooltip({ entry, date, position }) {
  const { t } = useTranslation();
  const align = position < 0.2 ? 'start-0' : position > 0.8 ? 'end-0' : 'start-1/2 -translate-x-1/2';
  return (
    <div
      className={cn(
        'pointer-events-none absolute top-0 z-10 rounded-lg bg-navy-950 px-3 py-2 text-xs whitespace-nowrap text-navy-100 shadow-lg',
        align,
      )}
    >
      <p>{date.format(parseDay(entry.day))}</p>
      <p className="mt-1">
        <span className="font-semibold text-white">{entry.questions}</span> {t('admin.overview.questionsUnit')}
      </p>
      <p>
        <span className="font-semibold text-white">{entry.notFound}</span> {t('admin.overview.notFoundUnit')}
      </p>
    </div>
  );
}
