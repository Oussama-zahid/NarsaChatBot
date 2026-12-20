/**
 * Lecture centralisée des variables d'environnement Vite.
 * Aucun autre fichier ne doit lire import.meta.env directement.
 */
const raw = import.meta.env;

function toBoolean(value, fallback) {
  if (value === undefined || value === null || value === '') return fallback;
  return String(value).trim().toLowerCase() === 'true';
}

function toPositiveNumber(value, fallback) {
  const n = Number(value);
  return Number.isFinite(n) && n > 0 ? n : fallback;
}

export const env = Object.freeze({
  /** URL de base de l'API Backend, sans slash final. */
  apiBaseUrl: String(raw.VITE_API_BASE_URL || 'http://localhost:5000/api').replace(/\/+$/, ''),
  /** Mode démo : true par défaut en développement, false en production. */
  useMockApi: toBoolean(raw.VITE_USE_MOCK_API, Boolean(raw.DEV)),
  /** Délai maximal d'attente d'une requête (ms). */
  apiTimeoutMs: toPositiveNumber(raw.VITE_API_TIMEOUT_MS, 30000),
  isDev: Boolean(raw.DEV),
});

/** Longueur maximale d'une question (alignée sur docs/API_CONTRACT.md). */
export const MAX_MESSAGE_LENGTH = 2000;
