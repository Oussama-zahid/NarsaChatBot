/**
 * Erreur normalisée renvoyée par TOUS les services (réels ou simulés).
 * L'interface n'affiche jamais le message technique : elle traduit `code`
 * via la clé i18n `errors.<code>`.
 */
export const ERROR_CODES = Object.freeze({
  NETWORK: 'network',
  OFFLINE: 'offline',
  TIMEOUT: 'timeout',
  CANCELED: 'canceled',
  BAD_REQUEST: 'badRequest',
  UNAUTHORIZED: 'unauthorized',
  NOT_FOUND: 'notFound',
  RATE_LIMIT: 'rateLimit',
  SERVER: 'server',
  UNKNOWN: 'unknown',
});

export class ApiError extends Error {
  constructor(code, { status = null, serverCode = null, detail = null, cause } = {}) {
    super(detail || code, { cause });
    this.name = 'ApiError';
    this.code = code;
    this.status = status;
    /** Code métier du Backend (« INVALID_CREDENTIALS »…), plus précis que le statut HTTP. */
    this.serverCode = serverCode;
    /** Message technique éventuel du serveur (journalisation uniquement). */
    this.detail = detail;
  }

  /** Une nouvelle tentative a-t-elle un sens ? */
  get retryable() {
    return ![ERROR_CODES.BAD_REQUEST, ERROR_CODES.UNAUTHORIZED, ERROR_CODES.NOT_FOUND].includes(this.code);
  }
}

/** Code d'erreur à partir d'un statut HTTP. */
export function codeFromStatus(status) {
  if (status === 400 || status === 422) return ERROR_CODES.BAD_REQUEST;
  if (status === 401 || status === 403) return ERROR_CODES.UNAUTHORIZED;
  if (status === 404) return ERROR_CODES.NOT_FOUND;
  if (status === 408) return ERROR_CODES.TIMEOUT;
  if (status === 429) return ERROR_CODES.RATE_LIMIT;
  if (status >= 500) return ERROR_CODES.SERVER;
  return ERROR_CODES.UNKNOWN;
}

/** Garantit une ApiError, quelle que soit l'erreur reçue. */
export function toApiError(error) {
  if (error instanceof ApiError) return error;
  if (error?.name === 'AbortError' || error?.name === 'CanceledError') {
    return new ApiError(ERROR_CODES.CANCELED, { cause: error });
  }
  return new ApiError(ERROR_CODES.UNKNOWN, { detail: error?.message ?? null, cause: error });
}

export const isCanceled = (error) => error?.code === ERROR_CODES.CANCELED;
