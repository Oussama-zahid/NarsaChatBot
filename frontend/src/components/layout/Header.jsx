import { useMatch, useNavigate } from 'react-router';
import { Menu, SquarePen } from 'lucide-react';
import Brand from '@/components/common/Brand';
import Button from '@/components/common/Button';
import ModeBadge from '@/components/common/ModeBadge';
import { useConversation } from '@/hooks/useChat';
import { useIsDesktop } from '@/hooks/useMediaQuery';
import { useTranslation } from '@/hooks/useTranslation';

/** En-tête de la zone de conversation. */
export default function Header({ onOpenSidebar, sidebarCollapsed }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const isDesktop = useIsDesktop();
  const conversationId = useMatch('/c/:conversationId')?.params.conversationId ?? null;
  const conversation = useConversation(conversationId);

  // Le logo est déjà visible dans la sidebar déployée sur ordinateur
  const showBrand = !isDesktop || sidebarCollapsed;
  const title = conversation ? conversation.title || t('conversation.untitled') : null;

  return (
    <header className="flex h-16 shrink-0 items-center gap-2 border-b border-slate-200/80 bg-white/85 px-2 backdrop-blur-md sm:gap-3 sm:px-4 lg:px-6">
      <Button
        variant="ghost"
        size="icon"
        icon={Menu}
        onClick={onOpenSidebar}
        aria-label={t('sidebar.open')}
        className="lg:hidden"
      />

      {showBrand && (
        <>
          <Brand showTagline={!title} className="shrink-0" />
          {title && <span className="hidden h-6 w-px bg-slate-200 sm:block" aria-hidden="true" />}
        </>
      )}

      <div className="min-w-0 flex-1">
        {title && (
          <h1
            className={
              showBrand
                ? 'hidden truncate text-sm font-medium text-slate-600 sm:block'
                : 'truncate text-[15px] font-semibold text-navy-950'
            }
            title={title}
          >
            {title}
          </h1>
        )}
      </div>

      <div className="hidden sm:block">
        <ModeBadge />
      </div>

      <Button
        variant="ghost"
        size="icon"
        icon={SquarePen}
        onClick={() => navigate('/')}
        aria-label={t('sidebar.newConversation')}
        title={t('sidebar.newConversation')}
        className={isDesktop && !sidebarCollapsed ? 'hidden' : undefined}
      />
    </header>
  );
}
