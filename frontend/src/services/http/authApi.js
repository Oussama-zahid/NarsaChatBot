/** Implémentation RÉELLE (REST) des comptes. */
import { api } from '../api';
import { ENDPOINTS } from '../endpoints';
import { toSession } from './mappers';

export const httpAuthApi = {
  async login({ email, password }) {
    const { data } = await api.post(ENDPOINTS.login(), { email, password });
    return toSession(data);
  },

  async register({ fullName, email, password, role, adminCode }) {
    const { data } = await api.post(ENDPOINTS.register(), {
      full_name: fullName,
      email,
      password,
      role,
      admin_code: role === 'admin' ? adminCode : null,
    });
    return toSession(data);
  },
};
