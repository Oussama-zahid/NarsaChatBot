import { lazy, Suspense } from 'react';
import { Route, Routes } from 'react-router';
import { GuestOnly, RequireAdmin, RequireAuth } from '@/components/auth/guards';
import Loader from '@/components/common/Loader';
import MainLayout from '@/components/layout/MainLayout';
import AuthPage from '@/pages/AuthPage';
import ChatPage from '@/pages/ChatPage';
import NotFoundPage from '@/pages/NotFoundPage';

// Chargées à la demande : les citoyens ne téléchargent pas les pages d'administration
const AdminLayout = lazy(() => import('@/components/admin/AdminLayout'));
const OverviewPage = lazy(() => import('@/pages/admin/OverviewPage'));
const QuestionsPage = lazy(() => import('@/pages/admin/QuestionsPage'));
const UsersPage = lazy(() => import('@/pages/admin/UsersPage'));

export default function App() {
  return (
    <Suspense fallback={<Loader className="h-dvh" size="lg" />}>
      <Routes>
        <Route element={<GuestOnly />}>
          <Route path="connexion" element={<AuthPage mode="login" />} />
          <Route path="inscription" element={<AuthPage mode="register" />} />
        </Route>
        <Route element={<RequireAuth />}>
          <Route element={<MainLayout />}>
            <Route index element={<ChatPage />} />
            <Route path="c/:conversationId" element={<ChatPage />} />
          </Route>
          <Route path="admin" element={<RequireAdmin />}>
            <Route element={<AdminLayout />}>
              <Route index element={<OverviewPage />} />
              <Route path="questions" element={<QuestionsPage />} />
              <Route path="comptes" element={<UsersPage />} />
            </Route>
          </Route>
        </Route>
        <Route path="*" element={<NotFoundPage />} />
      </Routes>
    </Suspense>
  );
}
