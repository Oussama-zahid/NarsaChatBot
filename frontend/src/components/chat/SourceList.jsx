import { memo } from 'react';
import { BookOpen, ChevronDown, ExternalLink, FileText } from 'lucide-react';
import { useTranslation } from '@/hooks/useTranslation';
import { hostnameOf } from '@/utils/url';

/** Sources / références fournies par le Backend (dépliables). */
function SourceList({ sources }) {
  const { t } = useTranslation();
  if (!sources?.length) return null;

  return (
    <details className="group/sources mt-4 rounded-xl border border-slate-200 bg-slate-50/60">
      <summary className="flex min-h-10 cursor-pointer list-none items-center gap-2 rounded-xl px-3 py-2 text-xs font-medium text-slate-600 transition hover:text-navy-800 focus-visible:outline-2 focus-visible:outline-navy-500 [&::-webkit-details-marker]:hidden">
        <BookOpen className="size-4 text-navy-500" aria-hidden="true" />
        {t('chat.sources', { count: sources.length })}
        <ChevronDown
          className="ms-auto size-4 transition-transform group-open/sources:rotate-180"
          aria-hidden="true"
        />
      </summary>
      <ul className="space-y-2 px-3 pb-3">
        {sources.map((source, index) => {
          const host = source.url ? hostnameOf(source.url) : '';
          const body = (
            <>
              <span className="grid size-8 shrink-0 place-items-center rounded-lg bg-white text-navy-600 ring-1 ring-slate-200">
                <FileText className="size-4" aria-hidden="true" />
              </span>
              <span className="min-w-0 flex-1">
                <span className="flex items-center gap-1.5 text-sm font-medium text-slate-800">
                  <span className="truncate">{source.title}</span>
                  {source.url && <ExternalLink className="size-3 shrink-0 text-slate-400" aria-hidden="true" />}
                </span>
                {host && <span className="block truncate text-xs text-navy-600">{host}</span>}
                {source.excerpt && (
                  <span className="mt-0.5 line-clamp-2 block text-xs leading-relaxed text-slate-500">
                    {source.excerpt}
                  </span>
                )}
              </span>
            </>
          );
          return (
            <li key={`${source.url ?? source.title}-${index}`}>
              {source.url ? (
                <a
                  href={source.url}
                  target="_blank"
                  rel="noopener noreferrer nofollow"
                  aria-label={`${source.title} — ${t('chat.openSource')}`}
                  className="flex gap-3 rounded-lg bg-white p-2.5 ring-1 ring-slate-200 transition hover:ring-navy-300 focus-visible:outline-2 focus-visible:outline-navy-500"
                >
                  {body}
                </a>
              ) : (
                <div className="flex gap-3 rounded-lg bg-white p-2.5 ring-1 ring-slate-200">{body}</div>
              )}
            </li>
          );
        })}
      </ul>
    </details>
  );
}

export default memo(SourceList);
