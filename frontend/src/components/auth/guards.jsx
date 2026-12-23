/** Règles d'accès aux pages. Le Backend applique les mêmes de son côté : ici, on guide seulement. */
import { Navigate, Outlet, useLocation } from 'react-router';
import { ChatProvider } from '@/context/ChatContext';
import { useSession } from '@/hooks/useSession';
import { landingPath } from '@/utils/authForm';

/** Pages réservées aux comptes connectés. L'état du chat naît et disparaît avec le compte. */
export function RequireAuth() {
  const { user, endedBy } = useSession();
  const { pathname, search } = useLocation();
  if (!user) {
    // Après une déconnexion volontaire, la personne suivante ne doit pas arriver sur la page quittée
    const state = endedBy === 'logout' ? null : { from: pathname + search };
    return <Navigate to="/connexion" replace state={state} />;
  }
  return (
    <ChatProvider key={user.id}>
      <Outlet />
    </ChatProvider>
  );
}

export function RequireAdmin() {
  const { user } = useSession();
  return user?.role === 'admin' ? <Outlet /> : <Navigate to="/" replace />;
}

/** Connexion et inscription : un compte déjà connecté est envoyé vers son espace. */
export function GuestOnly() {
  const { user } = useSession();
  const { state } = useLocation();
  return user ? <Navigate to={landingPath(user, state?.from)} replace /> : <Outlet />;
}
