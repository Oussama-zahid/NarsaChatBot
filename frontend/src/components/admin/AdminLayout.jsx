import { Link, NavLink, Outlet } from 'react-router';
import { ChartColumn, LogOut, MessageCircleQuestionMark, MessagesSquare, UsersRound } from 'lucide-react';
import Brand from '@/components/common/Brand';
import Button from '@/components/common/Button';
import ModeBadge from '@/components/common/ModeBadge';
import { useSession } from '@/hooks/useSession';
import { useTranslation } from '@/hooks/useTranslation';
import { authService } from '@/services/authService';
import { cn } from '@/utils/cn';

const TABS = [
  { to: '/admin', key: 'overview', Icon: ChartColumn, end: true },
  { to: '/admin/questions', key: 'questions', Icon: MessageCircleQuestionMark },
  { to: '/admin/comptes', key: 'users', Icon: UsersRound },
];

/** Structure des pages d'administration : en-tête, onglets et contenu. */
export default function AdminLayout() {
  const { t } = useTranslation();
  const { user } = useSession();

  return (
    <div className="flex h-dvh flex-col bg-slate-50">
      <header className="shrink-0 border-b border-slate-200 bg-white">
        <div className="mx-auto flex h-16 max-w-7xl items-center gap-3 px-4 sm:px-6">
          <Brand showTagline={false} className="flex-1" />
          <ModeBadge />
          <span className="hidden max-w-48 truncate text-sm text-slate-600 md:block" title={user?.email}>
            {user?.fullName}
          </span>
          <Link
            to="/"
            className="inline-flex h-10 items-center gap-2 rounded-xl bg-navy-50 px-3.5 text-sm font-medium text-navy-800 transition hover:bg-navy-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-navy-500"
          >
            <MessagesSquare className="size-[18px]" aria-hidden="true" />
            <span className="sr-only sm:not-sr-only">{t('admin.backToChat')}</span>
          </Link>
          <Button
            variant="ghost"
            size="icon"
            icon={LogOut}
            onClick={authService.logout}
            aria-label={t('account.logout')}
            title={t('account.logout')}
          />
        </div>
        <nav aria-label={t('admin.title')} className="mx-auto flex max-w-7xl gap-1 overflow-x-auto px-2 sm:px-4">
          {TABS.map(({ to, key, Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) =>
                cn(
                  'flex h-11 items-center gap-2 border-b-2 px-3 text-sm font-medium whitespace-nowrap transition',
                  'focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-navy-500',
                  isActive
                    ? 'border-navy-700 text-navy-900'
                    : 'border-transparent text-slate-500 hover:border-slate-300 hover:text-slate-800',
                )
              }
            >
              <Icon className="size-4" aria-hidden="true" />
              {t(`admin.tabs.${key}`)}
            </NavLink>
          ))}
        </nav>
      </header>
      <main className="min-h-0 flex-1 overflow-y-auto">
        <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
