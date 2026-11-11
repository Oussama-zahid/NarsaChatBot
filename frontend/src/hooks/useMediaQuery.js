import { useCallback, useSyncExternalStore } from 'react';

/** true si la media query correspond (mis à jour en direct). */
export function useMediaQuery(query) {
  const subscribe = useCallback(
    (onChange) => {
      const mql = window.matchMedia(query);
      mql.addEventListener('change', onChange);
      return () => mql.removeEventListener('change', onChange);
    },
    [query],
  );
  return useSyncExternalStore(
    subscribe,
    () => window.matchMedia(query).matches,
    () => false,
  );
}

/** Point de rupture « lg » de Tailwind (≥ 1024 px). */
export const useIsDesktop = () => useMediaQuery('(min-width: 1024px)');
