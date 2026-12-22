import { Link } from 'react-router';
import { ChevronRight, Flag, ThumbsDown, ThumbsUp } from 'lucide-react';
import { useTranslation } from '@/hooks/useTranslation';
import Card from './Card';

/** Avis des citoyens : part des 👍, répartition et accès direct aux réponses mal jugées. */
export default function SatisfactionCard({ satisfaction }) {
  const { t, dateLocale } = useTranslation();
  const { up, down, reported, rate } = satisfaction;
  const rows = [
    { key: 'up', count: up, Icon: ThumbsUp, color: 'text-emerald-700', to: '/admin/questions?avis=up' },
    { key: 'down', count: down, Icon: ThumbsDown, color: 'text-red-700', to: '/admin/questions?avis=down' },
    { key: 'reported', count: reported, Icon: Flag, color: 'text-amber-700', to: '/admin/questions?avis=reported' },
  ];

  return (
    <Card title={t('admin.satisfaction.title')} subtitle={t('admin.satisfaction.subtitle')}>
      <p className="text-4xl font-semibold tracking-tight text-navy-950">
        {rate === null ? '—' : new Intl.NumberFormat(dateLocale, { style: 'percent' }).format(rate)}
      </p>
      <p className="mt-0.5 text-xs text-slate-500">
        {rate === null ? t('admin.satisfaction.none') : t('admin.satisfaction.votes', { count: up + down })}
      </p>
      {rate !== null && (
        <div className="mt-4 flex h-2 gap-0.5 overflow-hidden rounded-full" aria-hidden="true">
          {up > 0 && <div className="bg-emerald-600" style={{ flexGrow: up }} />}
          {down > 0 && <div className="bg-red-600" style={{ flexGrow: down }} />}
        </div>
      )}
      <ul className="mt-4 divide-y divide-slate-100">
        {rows.map(({ key, count, Icon, color, to }) => (
          <li key={key}>
            <Link
              to={to}
              className="flex min-h-11 items-center gap-2.5 rounded-lg text-sm text-slate-700 hover:text-navy-900 focus-visible:outline-2 focus-visible:outline-navy-500"
            >
              <Icon className={`size-4 ${color}`} aria-hidden="true" />
              <span className="flex-1">{t(`admin.satisfaction.${key}`)}</span>
              <span className="font-medium tabular-nums">{count}</span>
              <ChevronRight className="size-4 text-slate-400 rtl:-scale-x-100" aria-hidden="true" />
            </Link>
          </li>
        ))}
      </ul>
    </Card>
  );
}
