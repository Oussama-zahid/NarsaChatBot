import { useCallback, useState } from 'react';
import { Outlet, useLocation } from 'react-router';
import { usePersistentState } from '@/hooks/usePersistentState';
import Header from './Header';
import Sidebar from './Sidebar';

/**
 * Structure générale : Sidebar + (Header / contenu de la page).
 * - Ordinateur : sidebar fixe, réductible (préférence mémorisée)
 * - Mobile / tablette : sidebar en tiroir, fermée automatiquement à chaque navigation
 */
export default function MainLayout() {
  const { pathname } = useLocation();
  const [collapsed, setCollapsed] = usePersistentState('narsa.sidebar.collapsed', false);

  // Le tiroir mobile est ouvert « pour une URL » : changer de page le ferme sans effet de bord
  const [drawerPath, setDrawerPath] = useState(null);
  const drawerOpen = drawerPath === pathname;

  const openDrawer = useCallback(() => setDrawerPath(pathname), [pathname]);
  const closeDrawer = useCallback(() => setDrawerPath(null), []);
  const toggleCollapsed = useCallback(() => setCollapsed((c) => !c), [setCollapsed]);

  return (
    <div className="flex h-dvh overflow-hidden bg-slate-50">
      <a
        href="#main-content"
        className="sr-only z-[70] rounded-lg bg-white px-4 py-2 text-sm font-medium text-navy-900 shadow-lg focus:not-sr-only focus:fixed focus:start-3 focus:top-3"
      >
        Aller au contenu principal
      </a>

      <Sidebar
        collapsed={collapsed}
        onToggleCollapse={toggleCollapsed}
        drawerOpen={drawerOpen}
        onCloseDrawer={closeDrawer}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <Header onOpenSidebar={openDrawer} sidebarCollapsed={collapsed} />
        <main id="main-content" tabIndex={-1} className="relative flex min-h-0 flex-1 flex-col outline-none">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
