/**
 * Utilitaires de dates (aucune dépendance externe, basés sur Intl).
 * Toutes les fonctions acceptent une date ISO, un timestamp ou un objet Date.
 */

const DAY_MS = 24 * 60 * 60 * 1000;

export const DATE_GROUPS = ['today', 'yesterday', 'last7Days', 'older'];

export function toDate(value) {
  if (value instanceof Date) return value;
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? null : d;
}

function startOfDay(date) {
  const d = new Date(date);
  d.setHours(0, 0, 0, 0);
  return d;
}

/** Nombre de jours calendaires entre deux dates (0 = même jour). */
export function calendarDaysBetween(date, now = new Date()) {
  return Math.round((startOfDay(now) - startOfDay(date)) / DAY_MS);
}

/** Heure courte : « 14:32 ». */
export function formatTime(value, locale = 'fr-FR') {
  const d = toDate(value);
  if (!d) return '';
  return new Intl.DateTimeFormat(locale, { hour: '2-digit', minute: '2-digit' }).format(d);
}

/** Date et heure courtes : « 11 nov. 2026, 14:32 ». */
export function formatDateTime(value, locale = 'fr-FR') {
  const d = toDate(value);
  if (!d) return '';
  return new Intl.DateTimeFormat(locale, { dateStyle: 'medium', timeStyle: 'short' }).format(d);
}

/** Date complète : « mercredi 11 novembre 2026 à 14:32 » (attribut title, lecteurs d'écran). */
export function formatFullDate(value, locale = 'fr-FR') {
  const d = toDate(value);
  if (!d) return '';
  return new Intl.DateTimeFormat(locale, { dateStyle: 'full', timeStyle: 'short' }).format(d);
}

/**
 * Date de dernière activité affichée dans la sidebar :
 * aujourd'hui → « 14:32 », hier → « Hier », < 7 jours → « lundi », sinon « 3 nov. » (+ année si différente).
 */
export function formatLastActivity(value, locale = 'fr-FR', now = new Date()) {
  const d = toDate(value);
  if (!d) return '';
  const days = calendarDaysBetween(d, now);
  if (days <= 0) return formatTime(d, locale);
  if (days === 1) {
    const label = new Intl.RelativeTimeFormat(locale, { numeric: 'auto' }).format(-1, 'day');
    return label.charAt(0).toUpperCase() + label.slice(1);
  }
  if (days < 7) return new Intl.DateTimeFormat(locale, { weekday: 'long' }).format(d);
  const sameYear = d.getFullYear() === now.getFullYear();
  return new Intl.DateTimeFormat(locale, {
    day: 'numeric',
    month: 'short',
    ...(sameYear ? {} : { year: 'numeric' }),
  }).format(d);
}

/** Groupe de date d'une conversation : today | yesterday | last7Days | older. */
export function getDateGroup(value, now = new Date()) {
  const d = toDate(value);
  if (!d) return 'older';
  const days = calendarDaysBetween(d, now);
  if (days <= 0) return 'today';
  if (days === 1) return 'yesterday';
  if (days < 7) return 'last7Days';
  return 'older';
}

/**
 * Regroupe et trie (plus récent d'abord) une liste d'éléments datés.
 * @returns {{ key: string, items: any[] }[]} groupes non vides, dans l'ordre DATE_GROUPS
 */
export function groupByDate(items, getDate = (item) => item.updatedAt, now = new Date()) {
  const buckets = Object.fromEntries(DATE_GROUPS.map((key) => [key, []]));
  const sorted = [...items].sort((a, b) => (toDate(getDate(b)) ?? 0) - (toDate(getDate(a)) ?? 0));
  for (const item of sorted) buckets[getDateGroup(getDate(item), now)].push(item);
  return DATE_GROUPS.filter((key) => buckets[key].length > 0).map((key) => ({ key, items: buckets[key] }));
}
