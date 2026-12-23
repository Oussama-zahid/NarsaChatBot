import { CircleCheck, CircleX, TriangleAlert } from 'lucide-react';
import { useRemoteData } from '@/hooks/useRemoteData';
import { useTranslation } from '@/hooks/useTranslation';
import { adminService } from '@/services/adminService';
import Card from './Card';

const STATUS = {
  up: { Icon: CircleCheck, color: 'text-emerald-700' },
  degraded: { Icon: TriangleAlert, color: 'text-amber-700' },
  down: { Icon: CircleX, color: 'text-red-700' },
};

/** État du Backend, de l'AI Engine et de la base de données, mesuré à l'ouverture de la page. */
export default function ServicesCard() {
  const { t } = useTranslation();
  const { data: services, error } = useRemoteData(adminService.services);

  return (
    <Card title={t('admin.services.title')} subtitle={t('admin.services.subtitle')}>
      {error && <p className="text-sm text-red-700">{t(`errors.${error.code}`)}</p>}
      {services?.length === 0 && <p className="text-sm text-slate-500">{t('app.demoModeHint')}</p>}
      <ul className="divide-y divide-slate-100">
        {services?.map(({ name, status, version, latencyMs }) => {
          const { Icon, color } = STATUS[status];
          return (
            <li key={name} className="flex min-h-11 items-center gap-2.5 text-sm">
              <Icon className={`size-4 shrink-0 ${color}`} aria-hidden="true" />
              <span className="flex-1 text-slate-700">
                {t(`admin.services.names.${name}`)}
                {version && <span className="ms-1.5 text-xs text-slate-500">{version}</span>}
              </span>
              <span className="text-xs text-slate-500">
                {t(`admin.services.status.${status}`)}
                {latencyMs !== null && ` · ${latencyMs} ms`}
              </span>
            </li>
          );
        })}
      </ul>
    </Card>
  );
}
