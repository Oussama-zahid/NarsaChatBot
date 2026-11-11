import { describe, expect, it } from 'vitest';
import { formatLastActivity, getDateGroup, groupByDate } from './formatDate';

const now = new Date(2026, 10, 11, 15, 0); // 11 nov. 2026, 15:00 (heure locale)
const at = (daysAgo, hours = 10) => new Date(2026, 10, 11 - daysAgo, hours, 30).toISOString();

describe('getDateGroup', () => {
  it('classe selon les jours calendaires', () => {
    expect(getDateGroup(at(0), now)).toBe('today');
    expect(getDateGroup(at(1, 23), now)).toBe('yesterday');
    expect(getDateGroup(at(3), now)).toBe('last7Days');
    expect(getDateGroup(at(6), now)).toBe('last7Days');
    expect(getDateGroup(at(7), now)).toBe('older');
    expect(getDateGroup('date invalide', now)).toBe('older');
  });
});

describe('groupByDate', () => {
  it('trie du plus récent au plus ancien et omet les groupes vides', () => {
    const items = [
      { id: 'a', updatedAt: at(10) },
      { id: 'b', updatedAt: at(0, 9) },
      { id: 'c', updatedAt: at(0, 12) },
      { id: 'd', updatedAt: at(2) },
    ];
    const groups = groupByDate(items, (i) => i.updatedAt, now);
    expect(groups.map((g) => g.key)).toEqual(['today', 'last7Days', 'older']);
    expect(groups[0].items.map((i) => i.id)).toEqual(['c', 'b']);
  });
});

describe('formatLastActivity', () => {
  it('affiche l’heure aujourd’hui et « Hier » la veille', () => {
    expect(formatLastActivity(at(0), 'fr-FR', now)).toBe('10:30');
    expect(formatLastActivity(at(1), 'fr-FR', now)).toBe('Hier');
  });
});
