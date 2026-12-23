import { describe, expect, it } from 'vitest';
import { countByDomain, labelIndexes, niceTicks, parseDay, sheetDomain } from './chart';

describe('niceTicks', () => {
  it.each([
    [0, [0, 1]],
    [1, [0, 1]],
    [3, [0, 1, 2, 3]],
    [7, [0, 2, 4, 6, 8]],
    [40, [0, 10, 20, 30, 40]],
    [130, [0, 50, 100, 150]],
  ])('max %i → %j', (max, ticks) => expect(niceTicks(max)).toEqual(ticks));

  it('couvre toujours la plus grande valeur, en nombres entiers', () => {
    for (let max = 1; max < 3000; max += 7) {
      const ticks = niceTicks(max);
      expect(ticks.at(-1)).toBeGreaterThanOrEqual(max);
      expect(ticks.length).toBeLessThanOrEqual(6);
      expect(ticks.every(Number.isInteger)).toBe(true);
    }
  });
});

describe('labelIndexes', () => {
  it('comprend le dernier jour sans surcharger l’axe', () => {
    expect(labelIndexes(7)).toEqual([0, 2, 4, 6]);
    expect(labelIndexes(30).at(-1)).toBe(29);
    expect(labelIndexes(90).length).toBeLessThanOrEqual(6);
    expect(labelIndexes(0)).toEqual([]);
  });
});

it('parseDay garde le jour quel que soit le fuseau', () => {
  const date = parseDay('2026-12-22');
  expect([date.getFullYear(), date.getMonth(), date.getDate()]).toEqual([2026, 11, 22]);
});

describe('domaines des fiches', () => {
  it('lit la lettre de la fiche', () => {
    expect(sheetDomain('Fiche C5 — Tarifs de la visite technique')).toBe('C');
    expect(sheetDomain('Fiche G10 — Rétention')).toBe('G');
    expect(sheetDomain('Conseils')).toBe('other');
  });

  it('additionne par domaine, du plus fréquent au moins fréquent', () => {
    const sources = [
      { name: 'Fiche C5 — Tarifs', count: 2 },
      { name: 'Fiche I3 — Mutation', count: 5 },
      { name: 'Fiche C1 — Visite', count: 4 },
    ];
    expect(countByDomain(sources)).toEqual([
      { name: 'C', count: 6 },
      { name: 'I', count: 5 },
    ]);
  });
});
