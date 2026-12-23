/** Calculs des graphiques de l'administration (aucun affichage ici). */

/** Graduations rondes de 0 jusqu'au-dessus de `max` : niceTicks(7) → [0, 2, 4, 6, 8]. Nombres entiers. */
export function niceTicks(max, target = 4) {
  if (!(max > 0)) return [0, 1];
  const rough = Math.max(max / target, 1);
  const magnitude = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 5, 10].map((factor) => factor * magnitude).find((candidate) => candidate >= rough);
  const count = Math.ceil(max / step);
  return Array.from({ length: count + 1 }, (_, index) => index * step);
}

/** Positions (index) d'au plus `target` étiquettes régulières, la dernière toujours comprise. */
export function labelIndexes(length, target = 6) {
  if (length === 0) return [];
  const step = Math.max(1, Math.ceil(length / target));
  const indexes = [];
  for (let index = length - 1; index >= 0; index -= step) indexes.unshift(index);
  return indexes;
}

/** « 2026-12-22 » → date locale (new Date(texte) la lirait en UTC et pourrait changer le jour). */
export function parseDay(day) {
  const [year, month, date] = day.split('-').map(Number);
  return new Date(year, month - 1, date);
}

/** Lettre des fiches (« Fiche C5 — … » → « C ») : chaque lettre est un domaine de la base de connaissances. */
export function sheetDomain(source) {
  return /^Fiche ([A-Z])\d/.exec(source)?.[1] ?? 'other';
}

/** Regroupe [{ name: fiche, count }] par domaine, du plus fréquent au moins fréquent. */
export function countByDomain(sources) {
  const counts = new Map();
  for (const { name, count } of sources) {
    const domain = sheetDomain(name);
    counts.set(domain, (counts.get(domain) ?? 0) + count);
  }
  return [...counts].map(([name, count]) => ({ name, count })).sort((a, b) => b.count - a.count);
}
