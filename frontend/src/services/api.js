import axios from 'axios';
import { env } from '@/config/env';
import { ApiError, ERROR_CODES, codeFromStatus } from './errors';

/**
 * Client HTTP unique de l'application.
 * - URL de base et délai d'attente issus de l'environnement
 * - JSON en entrée / sortie
 * - toutes les erreurs sont converties en ApiError
 */
export const api = axios.create({
  baseURL: env.apiBaseUrl,
  timeout: env.apiTimeoutMs,
  headers: {
    Accept: 'application/json',
    'Content-Type': 'application/json',
  },
});

// Point d'extension : authentification future (ex. jeton JWT stocké côté client)
// api.interceptors.request.use((config) => {
//   const token = getToken();
//   if (token) config.headers.Authorization = `Bearer ${token}`;
//   return config;
// });

function extractDetail(data) {
  if (!data) return null;
  if (typeof data === 'string') return data.slice(0, 300);
  return data.error?.message ?? data.message ?? (typeof data.detail === 'string' ? data.detail : null);
}

export function normalizeAxiosError(error) {
  if (axios.isCancel(error)) {
    return new ApiError(ERROR_CODES.CANCELED, { cause: error });
  }
  if (error.code === 'ECONNABORTED' || error.code === 'ETIMEDOUT') {
    return new ApiError(ERROR_CODES.TIMEOUT, { cause: error });
  }
  if (error.response) {
    const { status, data } = error.response;
    return new ApiError(codeFromStatus(status), { status, detail: extractDetail(data), cause: error });
  }
  if (typeof navigator !== 'undefined' && navigator.onLine === false) {
    return new ApiError(ERROR_CODES.OFFLINE, { cause: error });
  }
  // Pas de réponse : serveur arrêté, CORS, DNS…
  return new ApiError(ERROR_CODES.NETWORK, { detail: error.message, cause: error });
}

api.interceptors.response.use(
  (response) => response,
  (error) => Promise.reject(normalizeAxiosError(error)),
);
