import { useEffect, useState } from 'react';
import { ChevronLeft, ChevronRight, Search } from 'lucide-react';
import Button from '@/components/common/Button';
import { useTranslation } from '@/hooks/useTranslation';

const SEARCH_DELAY_MS = 350;

/** Recherche envoyée après une courte pause de frappe. */
export function SearchField({ value, onChange, label }) {
  const { t } = useTranslation();
  const [text, setText] = useState(value);

  useEffect(() => {
    if (text.trim() === value) return undefined;
    const timer = setTimeout(() => onChange(text.trim()), SEARCH_DELAY_MS);
    return () => clearTimeout(timer);
  }, [text, value, onChange]);

  return (
    <div className="relative min-w-56 flex-1 sm:max-w-sm">
      <Search className="pointer-events-none absolute start-3 top-1/2 size-4 -translate-y-1/2 text-slate-400" aria-hidden="true" />
      <input
        type="search"
        value={text}
        onChange={(event) => setText(event.target.value)}
        aria-label={label}
        placeholder={t('sidebar.searchPlaceholder')}
        maxLength={200}
        className="h-10 w-full rounded-xl border border-slate-300 bg-white ps-9 pe-3 text-sm focus:outline-2 focus:outline-offset-1 focus:outline-navy-500"
      />
    </div>
  );
}

/** Liste déroulante de filtre. options : [{ value, label }], la première étant « tout ». */
export function FilterSelect({ value, onChange, label, options }) {
  return (
    <select
      value={value}
      onChange={(event) => onChange(event.target.value)}
      aria-label={label}
      className="h-10 rounded-xl border border-slate-300 bg-white px-3 text-sm text-slate-700 focus:outline-2 focus:outline-offset-1 focus:outline-navy-500"
    >
      {options.map((option) => (
        <option key={option.value} value={option.value}>
          {option.label}
        </option>
      ))}
    </select>
  );
}

export function Pagination({ page, pageSize, total, onChange }) {
  const { t } = useTranslation();
  const pages = Math.max(1, Math.ceil(total / pageSize));
  if (pages === 1) return null;
  return (
    <nav aria-label={t('admin.pagination.label')} className="mt-4 flex items-center justify-center gap-3 text-sm text-slate-600">
      <Button
        variant="secondary"
        size="icon"
        icon={ChevronLeft}
        disabled={page <= 1}
        onClick={() => onChange(page - 1)}
        aria-label={t('admin.pagination.previous')}
      />
      <span className="tabular-nums">{t('admin.pagination.position', { page, pages })}</span>
      <Button
        variant="secondary"
        size="icon"
        icon={ChevronRight}
        disabled={page >= pages}
        onClick={() => onChange(page + 1)}
        aria-label={t('admin.pagination.next')}
      />
    </nav>
  );
}
