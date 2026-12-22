import { describe, expect, it } from 'vitest';
import { mockAdminApi } from './mockAdminApi';

describe('administration en mode démo', () => {
  it('compte réellement les conversations de démonstration', async () => {
    const [overview, questions] = await Promise.all([
      mockAdminApi.overview(30),
      mockAdminApi.questions({ page: 1, pageSize: 2 }),
    ]);
    expect(overview.perDay).toHaveLength(30);
    expect(overview.perDay.reduce((sum, day) => sum + day.questions, 0)).toBe(overview.questions);
    expect(questions.total).toBe(overview.totals.questions);
    expect(questions.items).toHaveLength(2);
  });

  it('filtre par texte et par avis', async () => {
    const [found, reported] = await Promise.all([
      mockAdminApi.questions({ page: 1, pageSize: 20, search: 'CARTE GRISE' }),
      mockAdminApi.questions({ page: 1, pageSize: 20, reported: true }),
    ]);
    expect(found.items.every((item) => item.question.includes('carte grise'))).toBe(true);
    expect(found.total).toBeGreaterThan(0);
    expect(reported.total).toBe(0);
  });
});
