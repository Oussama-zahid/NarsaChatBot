import { useCallback, useEffect, useState } from 'react';
import { isCanceled, toApiError } from '@/services/errors';

/**
 * Charge des données au montage, puis à chaque changement de `load` (à mémoriser avec useCallback).
 * Pendant un rechargement, les données précédentes restent disponibles : l'écran ne clignote pas.
 * @param {(options: { signal: AbortSignal }) => Promise<any>} load
 */
export function useRemoteData(load) {
  const [state, setState] = useState({ data: null, error: null, loading: true });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setState((previous) => ({ ...previous, error: null, loading: true }));
    load({ signal: controller.signal })
      .then((data) => setState({ data, error: null, loading: false }))
      .catch((err) => {
        const error = toApiError(err);
        if (!isCanceled(error)) setState((previous) => ({ ...previous, error, loading: false }));
      });
    return () => controller.abort();
  }, [load, attempt]);

  const reload = useCallback(() => setAttempt((n) => n + 1), []);
  return { ...state, reload };
}
