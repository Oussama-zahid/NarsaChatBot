import { useTranslation } from '@/hooks/useTranslation';

/**
 * Barres horizontales d'une même grandeur, la plus longue en premier.
 * @param {{ items: { name: string, count: number }[], label: (name: string) => string }} props
 */
export default function BarList({ items, label }) {
  const { t, dateLocale } = useTranslation();
  if (items.length === 0) return <p className="text-sm text-slate-500">{t('admin.noData')}</p>;

  const max = Math.max(...items.map((item) => item.count));
  const total = items.reduce((sum, item) => sum + item.count, 0);
  const percent = new Intl.NumberFormat(dateLocale, { style: 'percent' });

  return (
    <ul className="space-y-3">
      {items.map((item) => {
        const text = label(item.name);
        return (
          <li key={item.name} title={`${text} : ${item.count} (${percent.format(item.count / total)})`} className="group">
            <p className="truncate text-xs text-slate-600">{text}</p>
            <div className="mt-1 flex items-center gap-2">
              <div className="flex-1">
                <div
                  className="h-2.5 min-w-1 rounded-e-[4px] bg-chart transition-colors group-hover:bg-navy-900"
                  style={{ width: `${(item.count / max) * 100}%` }}
                />
              </div>
              <span className="w-8 shrink-0 text-end text-xs font-medium text-slate-800 tabular-nums">{item.count}</span>
            </div>
          </li>
        );
      })}
    </ul>
  );
}
