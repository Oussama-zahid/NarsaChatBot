import axios from 'axios';
import { env } from '@/config/env';
import { ApiError, ERROR_CODES, codeFromStatus } from './errors';
import { session } from './session';

/**
 * Client HTTP unique de l'application.
 * - URL de base et délai d'attente issus de l'environnement
 * - JSON en entrée / sortie
 * - jeton de la session joint à chaque requête ; un jeton refusé ferme la session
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

const bearer = (token) => `Bearer ${token}`;

api.interceptors.request.use((config) => {
  const { token } = session.get();
  if (token) config.headers.Authorization = bearer(token);
  return config;
});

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
    return new ApiError(codeFromStatus(status), {
      status,
      serverCode: data?.error?.code ?? null,
      detail: extractDetail(data),
      cause: error,
    });
  }
  if (typeof navigator !== 'undefined' && navigator.onLine === false) {
    return new ApiError(ERROR_CODES.OFFLINE, { cause: error });
  }
  // Pas de réponse : serveur arrêté, CORS, DNS…
  return new ApiError(ERROR_CODES.NETWORK, { detail: error.message, cause: error });
}

api.interceptors.response.use(
  (response) => response,
  (error) => {
    const apiError = normalizeAxiosError(error);
    const { token } = session.get();
    // Seulement si c'est bien le jeton actuel qui est refusé, pas celui d'une session précédente
    if (apiError.serverCode === 'NOT_AUTHENTICATED' && error.config?.headers?.Authorization === bearer(token)) {
      session.expire(token);
    }
    return Promise.reject(apiError);
  },
);
