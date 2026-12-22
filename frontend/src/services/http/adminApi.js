/** Implémentation RÉELLE (REST) de la page d'administration. */
import { api } from '../api';
import { ENDPOINTS } from '../endpoints';
import { toAdminQuestion, toAdminUser, toOverview, toServices, unwrapList } from './mappers';

/** Axios omet les paramètres undefined : un filtre vide n'est pas envoyé. */
const toParams = ({ pageSize, ...filters }) => ({ ...filters, page_size: pageSize });

export const httpAdminApi = {
  async overview(days, { signal } = {}) {
    const { data } = await api.get(ENDPOINTS.adminOverview(), { params: { days }, signal });
    return toOverview(data);
  },

  async questions(filters, { signal } = {}) {
    const { data } = await api.get(ENDPOINTS.adminQuestions(), { params: toParams(filters), signal });
    return { items: unwrapList(data, 'questions').map(toAdminQuestion), total: data.total };
  },

  async users(filters, { signal } = {}) {
    const { data } = await api.get(ENDPOINTS.adminUsers(), { params: toParams(filters), signal });
    return { items: unwrapList(data, 'users').map(toAdminUser), total: data.total };
  },

  async services({ signal } = {}) {
    const { data } = await api.get(ENDPOINTS.health(), { signal });
    return toServices(data);
  },
};
