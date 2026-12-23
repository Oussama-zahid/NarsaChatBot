/**
 * Données de la page d'administration (lecture seule).
 * Choisit l'implémentation selon VITE_USE_MOCK_API.
 */
import { env } from '@/config/env';
import { httpAdminApi } from './http/adminApi';
import { mockAdminApi } from './mock/mockAdminApi';

const impl = env.useMockApi ? mockAdminApi : httpAdminApi;

export const adminService = {
  overview: (days, options) => impl.overview(days, options),
  /** @param {{ page, pageSize, search?, outcome?, rating?, reported? }} filters */
  questions: (filters, options) => impl.questions(filters, options),
  /** @param {{ page, pageSize, search? }} filters */
  users: (filters, options) => impl.users(filters, options),
  services: (options) => impl.services(options),
};
