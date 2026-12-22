import { Link } from 'react-router';
import { LayoutDashboard, LogOut } from 'lucide-react';
import Button from '@/components/common/Button';
import { useSession } from '@/hooks/useSession';
import { useTranslation } from '@/hooks/useTranslation';
import { authService } from '@/services/authService';
import { cn } from '@/utils/cn';

/** Compte connecté, lien vers l'administration (administrateurs) et déconnexion. Pied de la sidebar. */
export default function AccountMenu({ compact = false }) {
  const { t } = useTranslation();
  const { user } = useSession();
  if (!user) return null;

  const adminLabel = t('account.admin');
  return (
    <div className={cn(compact ? 'flex flex-col items-center gap-1' : 'space-y-2')}>
      {user.role === 'admin' && (
        <Link
          to="/admin"
          title={adminLabel}
          aria-label={compact ? adminLabel : undefined}
          className={cn(
            'flex items-center gap-2.5 rounded-xl text-sm font-medium text-navy-100 transition hover:bg-white/10 hover:text-white',
            'focus-visible:outline-2 focus-visible:outline-navy-300',
            compact ? 'size-10 justify-center' : 'h-10 px-3',
          )}
        >
          <LayoutDashboard className="size-[18px] shrink-0" aria-hidden="true" />
          {!compact && adminLabel}
        </Link>
      )}
      <div className={cn('flex items-center gap-2', !compact && 'ps-3')}>
        {!compact && (
          <div className="min-w-0 flex-1 text-start">
            <p className="truncate text-sm font-medium text-white" title={user.email}>
              {user.fullName}
            </p>
            <p className="text-xs text-navy-300">{t(`roles.${user.role}`)}</p>
          </div>
        )}
        <Button
          variant="ghost-dark"
          size="icon"
          icon={LogOut}
          onClick={authService.logout}
          aria-label={t('account.logout')}
          title={t('account.logout')}
        />
      </div>
    </div>
  );
}
