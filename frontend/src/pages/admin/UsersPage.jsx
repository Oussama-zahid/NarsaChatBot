import { useCallback } from 'react';
import { Pagination, SearchField } from '@/components/admin/ListControls';
import ErrorMessage from '@/components/common/ErrorMessage';
import Loader from '@/components/common/Loader';
import { useListFilters } from '@/hooks/useListFilters';
import { useRemoteData } from '@/hooks/useRemoteData';
import { useTranslation } from '@/hooks/useTranslation';
import { adminService } from '@/services/adminService';
import { cn } from '@/utils/cn';
import { formatDateTime } from '@/utils/formatDate';

const PAGE_SIZE = 20;
const COLUMNS = ['name', 'role', 'createdAt', 'lastLoginAt', 'questions'];

/** Comptes inscrits : citoyens et administrateurs. */
export default function UsersPage() {
  const { t, dateLocale } = useTranslation();
  const { filters, page, setFilter } = useListFilters(['recherche']);
  const search = filters.recherche;

  const load = useCallback(
    (options) => adminService.users({ page, pageSize: PAGE_SIZE, search: search || undefined }, options),
    [page, search],
  );
  const { data, error, loading, reload } = useRemoteData(load);
  const onSearch = useCallback((value) => setFilter('recherche', value), [setFilter]);

  return (
    <>
      <title>{`${t('admin.tabs.users')} · ${t('app.name')}`}</title>
      <h1 className="text-xl font-semibold tracking-tight text-navy-950">{t('admin.tabs.users')}</h1>
      <div className="mt-4 flex flex-wrap items-center gap-3">
        <SearchField value={search} onChange={onSearch} label={t('admin.users.search')} />
        {data && (
          <p className="ms-auto text-sm text-slate-500" role="status">
            {t('admin.users.count', { count: data.total })}
          </p>
        )}
      </div>

      {error && <ErrorMessage error={error} onRetry={reload} className="py-16" />}
      {!data && loading && <Loader label={t('common.loading')} size="lg" className="py-24" />}
      {data && !error && (
        <div className={cn('mt-4 transition-opacity', loading && 'opacity-50')} aria-busy={loading}>
          <div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white">
            <table className="w-full min-w-[640px] text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-xs text-slate-500">
                <tr>
                  {COLUMNS.map((column) => (
                    <th
                      key={column}
                      className={cn('px-4 py-2.5 font-medium', column === 'questions' ? 'text-end' : 'text-start')}
                    >
                      {t(`admin.users.columns.${column}`)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.items.map((user) => (
                  <tr key={user.id}>
                    <td className="px-4 py-3">
                      <p className="font-medium text-navy-950">{user.fullName}</p>
                      <p className="text-xs text-slate-500">{user.email}</p>
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={cn(
                          'rounded-full px-2.5 py-0.5 text-xs font-medium',
                          user.role === 'admin' ? 'bg-navy-100 text-navy-800' : 'bg-slate-100 text-slate-700',
                        )}
                      >
                        {t(`roles.${user.role}`)}
                      </span>
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap text-slate-600">{formatDateTime(user.createdAt, dateLocale)}</td>
                    <td className="px-4 py-3 whitespace-nowrap text-slate-600">
                      {user.lastLoginAt ? formatDateTime(user.lastLoginAt, dateLocale) : '—'}
                    </td>
                    <td className="px-4 py-3 text-end tabular-nums">{user.questions}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {data.items.length === 0 && (
              <p className="py-16 text-center text-sm text-slate-500">{t('admin.users.empty')}</p>
            )}
          </div>
          <Pagination page={page} pageSize={PAGE_SIZE} total={data.total} onChange={(value) => setFilter('page', value)} />
        </div>
      )}
    </>
  );
}
