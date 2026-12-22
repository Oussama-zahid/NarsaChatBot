import { useCallback, useState } from 'react';
import BarList from '@/components/admin/BarList';
import Card, { StatTile } from '@/components/admin/Card';
import DayChart from '@/components/admin/DayChart';
import SatisfactionCard from '@/components/admin/SatisfactionCard';
import ServicesCard from '@/components/admin/ServicesCard';
import ErrorMessage from '@/components/common/ErrorMessage';
import Loader from '@/components/common/Loader';
import { useRemoteData } from '@/hooks/useRemoteData';
import { useTranslation } from '@/hooks/useTranslation';
import { adminService } from '@/services/adminService';
import { countByDomain } from '@/utils/chart';
import { cn } from '@/utils/cn';

const PERIODS = [7, 30, 90];
const TOP_SHEETS = 6;

/** Vue d'ensemble : activité, qualité des réponses, satisfaction et état du système. */
export default function OverviewPage() {
  const { t, dateLocale } = useTranslation();
  const [days, setDays] = useState(30);
  const load = useCallback((options) => adminService.overview(days, options), [days]);
  const { data, error, loading, reload } = useRemoteData(load);

  const number = new Intl.NumberFormat(dateLocale, { maximumFractionDigits: 1 });
  const percent = new Intl.NumberFormat(dateLocale, { style: 'percent' });

  return (
    <>
      <title>{`${t('admin.tabs.overview')} · ${t('app.name')}`}</title>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-xl font-semibold tracking-tight text-navy-950">{t('admin.tabs.overview')}</h1>
        <div role="group" aria-label={t('admin.overview.period')} className="flex rounded-xl border border-slate-200 bg-white p-1">
          {PERIODS.map((period) => (
            <button
              key={period}
              type="button"
              aria-pressed={days === period}
              onClick={() => setDays(period)}
              className={cn(
                'h-8 rounded-lg px-3 text-sm font-medium transition focus-visible:outline-2 focus-visible:outline-navy-500',
                days === period ? 'bg-navy-800 text-white' : 'text-slate-600 hover:bg-slate-100',
              )}
            >
              {t('admin.overview.lastDays', { days: period })}
            </button>
          ))}
        </div>
      </div>

      {error && <ErrorMessage error={error} onRetry={reload} className="py-16" />}
      {!data && loading && <Loader label={t('common.loading')} size="lg" className="py-24" />}

      {data && !error && (
        <div className={cn('mt-5 space-y-4 transition-opacity', loading && 'opacity-50')} aria-busy={loading}>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-5">
            <StatTile
              label={t('admin.overview.questions')}
              value={number.format(data.questions)}
              detail={t('admin.overview.questionsTotal', { total: number.format(data.totals.questions) })}
            />
            <StatTile
              label={t('admin.overview.activeUsers')}
              value={number.format(data.activeUsers)}
              detail={t('admin.overview.citizensTotal', { total: number.format(data.totals.citizens) })}
            />
            <StatTile
              label={t('admin.overview.answerRate')}
              value={data.answerRate === null ? '—' : percent.format(data.answerRate)}
              detail={t('admin.overview.answerRateHint')}
            />
            <StatTile
              label={t('admin.overview.satisfaction')}
              value={data.satisfaction.rate === null ? '—' : percent.format(data.satisfaction.rate)}
              detail={t('admin.satisfaction.votes', { count: data.satisfaction.up + data.satisfaction.down })}
            />
            <StatTile
              label={t('admin.overview.responseTime')}
              value={data.averageResponseMs === null ? '—' : `${number.format(data.averageResponseMs / 1000)} s`}
              detail={t('admin.overview.responseTimeHint')}
            />
          </div>

          <Card title={t('admin.overview.perDay')}>
            <DayChart days={data.perDay} />
          </Card>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            <SatisfactionCard satisfaction={data.satisfaction} />
            <Card title={t('admin.overview.domains')} subtitle={t('admin.overview.domainsHint')}>
              <BarList items={countByDomain(data.mainSources)} label={(name) => t(`admin.domains.${name}`)} />
            </Card>
            <Card title={t('admin.overview.sheets')} subtitle={t('admin.overview.sheetsHint')}>
              <BarList items={data.mainSources.slice(0, TOP_SHEETS)} label={(name) => name} />
            </Card>
            <Card title={t('admin.overview.outcomes')}>
              <BarList items={data.outcomes} label={(name) => t(`outcomes.${name}`)} />
            </Card>
            <Card title={t('admin.overview.languages')}>
              <BarList items={data.languages} label={(name) => t(`languages.${name}`)} />
            </Card>
            <ServicesCard />
          </div>
        </div>
      )}
    </>
  );
}
