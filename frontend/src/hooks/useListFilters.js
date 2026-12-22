import { useCallback, useMemo } from 'react';
import { useSearchParams } from 'react-router';

/**
 * Filtres et page d'une liste, gardés dans l'URL : un lien peut ouvrir une liste déjà filtrée,
 * et le bouton « précédent » du navigateur revient au filtre d'avant.
 * @param {string[]} names noms des filtres dans l'URL
 */
export function useListFilters(names) {
  const [params, setParams] = useSearchParams();
  const key = names.join(',');

  const filters = useMemo(
    () => Object.fromEntries(key.split(',').map((name) => [name, params.get(name) ?? ''])),
    [params, key],
  );
  const page = Math.max(1, Number.parseInt(params.get('page') ?? '1', 10) || 1);

  /** Change une valeur ; changer un filtre ramène à la première page. */
  const setFilter = useCallback(
    (name, value) =>
      setParams(
        (previous) => {
          const next = new URLSearchParams(previous);
          if (name !== 'page') next.delete('page');
          if (value === '' || value === 1) next.delete(name);
          else next.set(name, value);
          return next;
        },
        { replace: name === 'recherche' },
      ),
    [setParams],
  );

  return { filters, page, setFilter };
}
