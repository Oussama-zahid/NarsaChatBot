import { useCallback } from 'react';
import { FilterSelect, Pagination, SearchField } from '@/components/admin/ListControls';
import QuestionItem from '@/components/admin/QuestionItem';
import ErrorMessage from '@/components/common/ErrorMessage';
import Loader from '@/components/common/Loader';
import { useListFilters } from '@/hooks/useListFilters';
import { useRemoteData } from '@/hooks/useRemoteData';
import { useTranslation } from '@/hooks/useTranslation';
import { adminService } from '@/services/adminService';
import { cn } from '@/utils/cn';

const PAGE_SIZE = 20;
const OUTCOMES = ['answered', 'not_found', 'off_topic', 'small_talk'];
const REVIEWS = ['up', 'down', 'reported'];

/** Toutes les questions posées, avec la réponse donnée et l'avis du citoyen. */
export default function QuestionsPage() {
  const { t } = useTranslation();
  const { filters, page, setFilter } = useListFilters(['recherche', 'issue', 'avis']);
  const { recherche: search, issue, avis } = filters;

  // Une valeur inconnue dans l'URL est ignorée
  const outcome = OUTCOMES.includes(issue) ? issue : '';
  const review = REVIEWS.includes(avis) ? avis : '';

  const load = useCallback(
    (options) =>
      adminService.questions(
        {
          page,
          pageSize: PAGE_SIZE,
          search: search || undefined,
          outcome: outcome || undefined,
          rating: review && review !== 'reported' ? review : undefined,
          reported: review === 'reported' ? true : undefined,
        },
        options,
      ),
    [page, search, outcome, review],
  );
  const { data, error, loading, reload } = useRemoteData(load);
  const onSearch = useCallback((value) => setFilter('recherche', value), [setFilter]);

  return (
    <>
      <title>{`${t('admin.tabs.questions')} · ${t('app.name')}`}</title>
      <h1 className="text-xl font-semibold tracking-tight text-navy-950">{t('admin.tabs.questions')}</h1>
      <div className="mt-4 flex flex-wrap items-center gap-3">
        <SearchField value={search} onChange={onSearch} label={t('admin.questions.search')} />
        <FilterSelect
          value={outcome}
          onChange={(value) => setFilter('issue', value)}
          label={t('admin.overview.outcomes')}
          options={[
            { value: '', label: t('admin.questions.allOutcomes') },
            ...OUTCOMES.map((value) => ({ value, label: t(`outcomes.${value}`) })),
          ]}
        />
        <FilterSelect
          value={review}
          onChange={(value) => setFilter('avis', value)}
          label={t('admin.satisfaction.title')}
          options={[
            { value: '', label: t('admin.questions.allReviews') },
            ...REVIEWS.map((value) => ({ value, label: t(`admin.satisfaction.${value}`) })),
          ]}
        />
        {data && (
          <p className="ms-auto text-sm text-slate-500" role="status">
            {t('admin.questions.count', { count: data.total })}
          </p>
        )}
      </div>

      {error && <ErrorMessage error={error} onRetry={reload} className="py-16" />}
      {!data && loading && <Loader label={t('common.loading')} size="lg" className="py-24" />}
      {data && !error && (
        <div className={cn('mt-4 transition-opacity', loading && 'opacity-50')} aria-busy={loading}>
          {data.items.length === 0 ? (
            <p className="rounded-2xl border border-slate-200 bg-white py-16 text-center text-sm text-slate-500">
              {t('admin.questions.empty')}
            </p>
          ) : (
            <ul className="divide-y divide-slate-100 overflow-hidden rounded-2xl border border-slate-200 bg-white">
              {data.items.map((item) => (
                <QuestionItem key={item.id} item={item} />
              ))}
            </ul>
          )}
          <Pagination page={page} pageSize={PAGE_SIZE} total={data.total} onChange={(value) => setFilter('page', value)} />
        </div>
      )}
    </>
  );
}
