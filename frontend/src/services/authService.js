/**
 * Inscription, connexion et déconnexion.
 * Choisit l'implémentation selon VITE_USE_MOCK_API.
 */
import { env } from '@/config/env';
import { httpAuthApi } from './http/authApi';
import { mockAuthApi } from './mock/mockAuthApi';
import { session } from './session';

const impl = env.useMockApi ? mockAuthApi : httpAuthApi;

export const authService = {
  /** @param {{ email: string, password: string }} credentials */
  async login(credentials) {
    session.open(await impl.login(credentials));
  },

  /** @param {{ fullName, email, password, role: 'citizen' | 'admin', adminCode?: string }} account */
  async register(account) {
    session.open(await impl.register(account));
  },

  logout: () => session.logout(),
};
