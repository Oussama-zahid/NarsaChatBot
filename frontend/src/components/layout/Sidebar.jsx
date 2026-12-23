import { useCallback, useDeferredValue, useEffect, useMemo, useRef, useState } from 'react';
import { useMatch, useNavigate } from 'react-router';
import { PanelLeftClose, PanelLeftOpen, Search, SquarePen, X, MessagesSquare, SearchX } from 'lucide-react';
import Brand from '@/components/common/Brand';
import Button from '@/components/common/Button';
import ConfirmDialog from '@/components/common/ConfirmDialog';
import { Skeleton } from '@/components/common/Loader';
import { useChatActions, useChatState } from '@/hooks/useChat';
import { useIsDesktop } from '@/hooks/useMediaQuery';
import { useToast } from '@/hooks/useToast';
import { useTranslation } from '@/hooks/useTranslation';
import { isMockMode } from '@/services/conversationService';
import { cn } from '@/utils/cn';
import { groupByDate } from '@/utils/formatDate';
import AccountMenu from './AccountMenu';
import ConversationItem from './ConversationItem';

const normalize = (text) =>
  String(text ?? '')
    .toLowerCase()
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '');

export default function Sidebar({ collapsed, onToggleCollapse, drawerOpen, onCloseDrawer }) {
  const { t } = useTranslation();
  const toast = useToast();
  const navigate = useNavigate();
  const isDesktop = useIsDesktop();
  const activeId = useMatch('/c/:conversationId')?.params.conversationId ?? null;

  const { conversations, conversationsStatus } = useChatState();
  const { loadConversations, deleteConversation } = useChatActions();

  const [query, setQuery] = useState('');
  const deferredQuery = useDeferredValue(query);
  const [toDelete, setToDelete] = useState(null);
  const [deleting, setDeleting] = useState(false);
  const searchRef = useRef(null);
  const closeButtonRef = useRef(null);

  // Sur mobile, le contenu est toujours déployé ; « réduit » ne concerne que l'ordinateur
  const isRail = isDesktop && collapsed;
  const hiddenOnMobile = !isDesktop && !drawerOpen;

  const groups = useMemo(() => {
    const q = normalize(deferredQuery.trim());
    const filtered = q ? conversations.filter((c) => normalize(c.title || t('conversation.untitled')).includes(q)) : conversations;
    return groupByDate(filtered);
  }, [conversations, deferredQuery, t]);

  // Tiroir mobile : focus initial + fermeture avec Échap
  useEffect(() => {
    if (!drawerOpen || isDesktop) return;
    closeButtonRef.current?.focus();
    const onKey = (e) => e.key === 'Escape' && onCloseDrawer();
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [drawerOpen, isDesktop, onCloseDrawer]);

  const startNewConversation = useCallback(() => {
    navigate('/');
    onCloseDrawer();
  }, [navigate, onCloseDrawer]);

  const focusSearch = useCallback(() => {
    if (collapsed) onToggleCollapse();
    requestAnimationFrame(() => searchRef.current?.focus());
  }, [collapsed, onToggleCollapse]);

  const confirmDelete = useCallback(async () => {
    if (!toDelete) return;
    setDeleting(true);
    try {
      await deleteConversation(toDelete.id);
      if (toDelete.id === activeId) navigate('/', { replace: true });
      toast.success(t('conversation.deleted'));
      setToDelete(null);
    } catch {
      toast.error(t('conversation.deleteError'));
    } finally {
      setDeleting(false);
    }
  }, [toDelete, deleteConversation, activeId, navigate, toast, t]);

  const titleOf = (c) => c?.title || t('conversation.untitled');

  return (
    <>
      {/* Voile du tiroir mobile */}
      {drawerOpen && !isDesktop && (
        <div
          className="fixed inset-0 z-30 animate-fade-in bg-navy-950/55 backdrop-blur-[2px] lg:hidden"
          onClick={onCloseDrawer}
          aria-hidden="true"
        />
      )}

      <aside
        aria-label={t('sidebar.label')}
        inert={hiddenOnMobile}
        className={cn(
          'fixed inset-y-0 start-0 z-40 flex w-[min(20rem,86vw)] flex-col bg-navy-950 text-navy-100 shadow-2xl transition-[translate,width] duration-300 ease-out',
          'lg:static lg:z-auto lg:shadow-none',
          isRail ? 'lg:w-[76px]' : 'lg:w-[288px]',
          hiddenOnMobile && 'max-lg:ltr:-translate-x-full max-lg:rtl:translate-x-full',
        )}
      >
        {/* En-tête */}
        <div className={cn('flex h-16 shrink-0 items-center gap-2 px-4', isRail && 'justify-center px-0')}>
          {isRail ? (
            <button
              type="button"
              onClick={onToggleCollapse}
              aria-label={t('sidebar.expand')}
              title={t('sidebar.expand')}
              className="group relative grid size-11 place-items-center rounded-xl focus-visible:outline-2 focus-visible:outline-navy-300"
            >
              <img src="/logo.svg" alt="" className="size-9 rounded-[10px] transition group-hover:opacity-0" />
              <PanelLeftOpen
                className="absolute size-5 text-white opacity-0 transition group-hover:opacity-100 rtl:-scale-x-100"
                aria-hidden="true"
              />
            </button>
          ) : (
            <>
              <Brand tone="dark" className="flex-1" />
              {isDesktop ? (
                <Button
                  variant="ghost-dark"
                  size="icon-sm"
                  icon={PanelLeftClose}
                  onClick={onToggleCollapse}
                  aria-label={t('sidebar.collapse')}
                  title={t('sidebar.collapse')}
                  className="rtl:[&_svg]:-scale-x-100"
                />
              ) : (
                <Button
                  ref={closeButtonRef}
                  variant="ghost-dark"
                  size="icon"
                  icon={X}
                  onClick={onCloseDrawer}
                  aria-label={t('sidebar.close')}
                />
              )}
            </>
          )}
        </div>

        {/* Actions */}
        <div className={cn('shrink-0 space-y-3 px-3 pb-3', isRail && 'flex flex-col items-center space-y-2 px-0')}>
          {isRail ? (
            <>
              <Button
                variant="light"
                size="icon"
                icon={SquarePen}
                onClick={startNewConversation}
                aria-label={t('sidebar.newConversation')}
                title={t('sidebar.newConversation')}
              />
              <Button
                variant="ghost-dark"
                size="icon"
                icon={Search}
                onClick={focusSearch}
                aria-label={t('sidebar.searchLabel')}
                title={t('sidebar.searchLabel')}
              />
            </>
          ) : (
            <>
              <Button variant="light" icon={SquarePen} onClick={startNewConversation} className="w-full justify-start">
                {t('sidebar.newConversation')}
              </Button>

              <div className="relative">
                <label htmlFor="conversation-search" className="sr-only">
                  {t('sidebar.searchLabel')}
                </label>
                <Search
                  className="pointer-events-none absolute start-3 top-1/2 size-4 -translate-y-1/2 text-navy-300"
                  aria-hidden="true"
                />
                <input
                  ref={searchRef}
                  id="conversation-search"
                  type="search"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  onKeyDown={(e) => e.key === 'Escape' && query && (e.stopPropagation(), setQuery(''))}
                  placeholder={t('sidebar.searchPlaceholder')}
                  autoComplete="off"
                  className="h-11 w-full rounded-xl border border-white/10 bg-white/[0.06] ps-9 pe-9 text-base text-white placeholder:text-navy-300 transition focus:border-navy-400 focus:bg-white/10 focus:outline-none sm:h-10 sm:text-sm [&::-webkit-search-cancel-button]:hidden"
                />
                {query && (
                  <button
                    type="button"
                    onClick={() => {
                      setQuery('');
                      searchRef.current?.focus();
                    }}
                    aria-label={t('sidebar.clearSearch')}
                    className="absolute end-1.5 top-1/2 grid size-8 -translate-y-1/2 place-items-center rounded-lg text-navy-300 hover:bg-white/10 hover:text-white"
                  >
                    <X className="size-4" aria-hidden="true" />
                  </button>
                )}
              </div>
            </>
          )}
        </div>

        {/* Historique */}
        {!isRail && (
          <nav aria-label={t('sidebar.label')} className="scrollbar-dark min-h-0 flex-1 overflow-y-auto px-3 pb-4">
            {conversationsStatus === 'loading' || conversationsStatus === 'idle' ? (
              <div className="space-y-2 pt-3" role="status" aria-label={t('common.loading')}>
                {[70, 55, 80, 62, 48].map((w) => (
                  <Skeleton key={w} className="h-9 bg-white/[0.07]" style={{ width: `${w}%` }} />
                ))}
              </div>
            ) : conversationsStatus === 'error' ? (
              <div role="alert" className="mt-4 rounded-xl border border-white/10 bg-white/5 p-4 text-sm">
                <p className="text-navy-100">{t('sidebar.loadError')}</p>
                <button
                  type="button"
                  onClick={loadConversations}
                  className="mt-2 font-medium text-white underline underline-offset-2"
                >
                  {t('chat.retry')}
                </button>
              </div>
            ) : groups.length === 0 ? (
              <div className="mt-8 flex flex-col items-center px-4 text-center">
                {query ? (
                  <SearchX className="size-8 text-navy-400" aria-hidden="true" />
                ) : (
                  <MessagesSquare className="size-8 text-navy-400" aria-hidden="true" />
                )}
                <p className="mt-3 text-sm text-navy-200">
                  {query ? t('sidebar.noResults', { query }) : t('sidebar.empty')}
                </p>
                {!query && <p className="mt-1 text-xs text-navy-400">{t('sidebar.emptyHint')}</p>}
              </div>
            ) : (
              groups.map((group) => (
                <section key={group.key} aria-labelledby={`group-${group.key}`} className="mt-4 first:mt-1">
                  <h2
                    id={`group-${group.key}`}
                    className="px-3 pb-1.5 text-[11px] font-semibold tracking-wider text-navy-400 uppercase"
                  >
                    {t(`sidebar.groups.${group.key}`)}
                  </h2>
                  <ul className="space-y-0.5">
                    {group.items.map((conversation) => (
                      <ConversationItem
                        key={conversation.id}
                        conversation={conversation}
                        isActive={conversation.id === activeId}
                        onSelect={onCloseDrawer}
                        onDelete={setToDelete}
                      />
                    ))}
                  </ul>
                </section>
              ))
            )}
          </nav>
        )}

        {isRail && <div className="flex-1" />}

        {/* Compte */}
        <div className={cn('shrink-0 border-t border-white/[0.06] px-3 py-3', isRail && 'px-2')}>
          <AccountMenu compact={isRail} />
        </div>

        {/* Pied */}
        <div className={cn('shrink-0 border-t border-white/[0.06] px-4 py-3', isRail && 'px-2 text-center')}>
          {isRail ? (
            <span
              className={cn('mx-auto block size-2 rounded-full', isMockMode ? 'bg-amber-400' : 'bg-emerald-400')}
              title={isMockMode ? t('app.demoMode') : t('app.liveMode')}
            />
          ) : (
            <div className="flex items-center justify-between gap-2 text-xs text-navy-300">
              <span className="inline-flex items-center gap-2">
                <span
                  className={cn('size-2 rounded-full', isMockMode ? 'bg-amber-400' : 'bg-emerald-400')}
                  aria-hidden="true"
                />
                {isMockMode ? t('app.demoMode') : t('app.liveMode')}
              </span>
              <span>{t('app.footer', { version: __APP_VERSION__ })}</span>
            </div>
          )}
        </div>
      </aside>

      <ConfirmDialog
        open={Boolean(toDelete)}
        title={t('conversation.deleteTitle')}
        description={t('conversation.deleteText', { title: titleOf(toDelete) })}
        confirmLabel={t('conversation.deleteConfirm')}
        onConfirm={confirmDelete}
        onCancel={() => setToDelete(null)}
        loading={deleting}
      />
    </>
  );
}
