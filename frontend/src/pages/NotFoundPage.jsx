import { Link } from 'react-router';
import { ArrowLeft } from 'lucide-react';
import Brand from '@/components/common/Brand';
import { useTranslation } from '@/hooks/useTranslation';

export default function NotFoundPage() {
  const { t } = useTranslation();
  return (
    <div className="flex min-h-dvh flex-col bg-slate-50">
      <title>{`${t('notFound.title')} · ${t('app.name')}`}</title>
      <header className="px-4 py-4 sm:px-8">
        <Brand />
      </header>
      <main className="flex flex-1 items-center justify-center px-6 pb-16">
        <div className="max-w-md animate-slide-up text-center">
          <p className="bg-gradient-to-b from-navy-700 to-navy-950 bg-clip-text text-7xl font-bold tracking-tight text-transparent sm:text-8xl">
            {t('notFound.code')}
          </p>
          <h1 className="mt-4 text-2xl font-semibold text-navy-950">{t('notFound.title')}</h1>
          <p className="mt-2 text-slate-600">{t('notFound.text')}</p>
          <Link
            to="/"
            className="mt-8 inline-flex h-11 items-center gap-2 rounded-xl bg-navy-800 px-5 text-sm font-medium text-white shadow-sm transition hover:bg-navy-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-navy-500"
          >
            <ArrowLeft className="size-4 rtl:-scale-x-100" aria-hidden="true" />
            {t('notFound.back')}
          </Link>
        </div>
      </main>
    </div>
  );
}
