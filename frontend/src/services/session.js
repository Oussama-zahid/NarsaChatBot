/**
 * Session de l'utilisateur connecté : jeton du Backend et compte affiché.
 *
 * Petit magasin externe (sans React) : le client HTTP y lit le jeton, l'interface s'y abonne avec
 * useSession(). Gardée dans localStorage pour survivre à un rechargement, et partagée entre onglets.
 * Le rôle ne sert qu'à l'affichage : c'est le Backend qui autorise ou refuse chaque requête.
 */
import { storage } from '@/utils/storage';

const STORAGE_KEY = 'narsa.session';

/** endedBy : null | 'logout' | 'expired' — pourquoi il n'y a plus de session. */
const signedOut = (endedBy = null) => Object.freeze({ user: null, token: null, expiresAt: null, endedBy });

function read() {
  const saved = storage.getJSON(STORAGE_KEY);
  if (!saved?.token || !saved.user?.id) return signedOut();
  if (!(new Date(saved.expiresAt) > new Date())) return signedOut('expired');
  return Object.freeze({ user: saved.user, token: saved.token, expiresAt: saved.expiresAt, endedBy: null });
}

let current = read();
const listeners = new Set();

function change(next) {
  current = next;
  listeners.forEach((listener) => listener());
}

function end(reason) {
  if (!current.token) return;
  storage.remove(STORAGE_KEY);
  change(signedOut(reason));
}

export const session = {
  /** Instantané stable : le même objet tant que la session ne change pas. */
  get: () => current,

  open({ user, token, expiresAt }) {
    storage.setJSON(STORAGE_KEY, { user, token, expiresAt });
    change(Object.freeze({ user, token, expiresAt, endedBy: null }));
  },

  logout: () => end('logout'),

  /** Jeton refusé par le Backend. Sans effet si une autre session a été ouverte entre-temps. */
  expire(token) {
    if (token === current.token) end('expired');
  },

  subscribe(listener) {
    listeners.add(listener);
    return () => listeners.delete(listener);
  },
};

// Connexion ou déconnexion dans un autre onglet
if (typeof window !== 'undefined') {
  window.addEventListener('storage', (event) => {
    if (event.key === STORAGE_KEY || event.key === null) change(read());
  });
}
