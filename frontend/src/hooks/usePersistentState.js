import { useCallback, useState } from 'react';
import { storage } from '@/utils/storage';

/** useState persisté dans localStorage (préférences d'interface uniquement). */
export function usePersistentState(key, initialValue) {
  const [value, setValue] = useState(() => storage.getJSON(key, initialValue));

  const update = useCallback(
    (next) => {
      setValue((prev) => {
        const resolved = typeof next === 'function' ? next(prev) : next;
        storage.setJSON(key, resolved);
        return resolved;
      });
    },
    [key],
  );

  return [value, update];
}
