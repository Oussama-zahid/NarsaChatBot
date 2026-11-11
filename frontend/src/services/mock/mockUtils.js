import { ApiError, ERROR_CODES } from '../errors';

/** Attente simulée, annulable via AbortSignal (comme une vraie requête). */
export function delay(ms, signal) {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new ApiError(ERROR_CODES.CANCELED));
      return;
    }
    const onAbort = () => {
      clearTimeout(timer);
      reject(new ApiError(ERROR_CODES.CANCELED));
    };
    const timer = setTimeout(() => {
      signal?.removeEventListener('abort', onAbort);
      resolve();
    }, ms);
    signal?.addEventListener('abort', onAbort, { once: true });
  });
}

export function randomBetween(min, max) {
  return Math.round(min + Math.random() * (max - min));
}

export const minutesAgo = (now, minutes) => new Date(now.getTime() - minutes * 60_000).toISOString();
