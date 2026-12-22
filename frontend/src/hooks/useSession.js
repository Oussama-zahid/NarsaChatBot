import { useSyncExternalStore } from 'react';
import { session } from '@/services/session';

/** Session en cours : const { user, endedBy } = useSession(); user vaut null si personne n'est connecté. */
export function useSession() {
  return useSyncExternalStore(session.subscribe, session.get);
}
