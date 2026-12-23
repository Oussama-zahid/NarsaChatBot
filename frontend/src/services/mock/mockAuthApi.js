/**
 * Implémentation SIMULÉE des comptes — même interface que http/authApi.js.
 * Aucun mot de passe n'est vérifié ni gardé. À la connexion, une adresse qui commence par
 * « admin » ouvre l'espace d'administration.
 */
import { delay, randomBetween } from './mockUtils';

const SESSION_MS = 8 * 60 * 60 * 1000;

async function open({ fullName, email, role }) {
  await delay(randomBetween(250, 500));
  return {
    token: 'demo',
    expiresAt: new Date(Date.now() + SESSION_MS).toISOString(),
    user: { id: `demo_${email}`, fullName, email, role },
  };
}

export const mockAuthApi = {
  login: ({ email }) =>
    open({ fullName: email.split('@')[0], email, role: email.startsWith('admin') ? 'admin' : 'citizen' }),
  register: ({ fullName, email, role }) => open({ fullName, email, role }),
};
