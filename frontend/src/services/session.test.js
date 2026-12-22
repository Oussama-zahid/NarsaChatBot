import { beforeEach, describe, expect, it, vi } from 'vitest';

const USER = { id: 'user_1', fullName: 'Sara Alami', email: 'sara@example.ma', role: 'citizen' };
const inOneHour = () => new Date(Date.now() + 3_600_000).toISOString();

/** Recharge les modules, comme un rechargement de page ; `stored` est le contenu de localStorage. */
async function reload(stored = {}) {
  const data = new Map(Object.entries(stored));
  vi.stubGlobal('window', {
    localStorage: {
      getItem: (key) => data.get(key) ?? null,
      setItem: (key, value) => data.set(key, value),
      removeItem: (key) => data.delete(key),
    },
    addEventListener: () => {},
  });
  vi.resetModules();
  const { session } = await import('./session');
  const { api } = await import('./api');
  return { session, api, data };
}

/** Répond à la place du serveur ; mémorise l'en-tête reçu. */
function respond(api, status, body = {}) {
  const seen = [];
  api.defaults.adapter = async (config) => {
    seen.push(config.headers.Authorization);
    if (status < 400) return { data: body, status, headers: {}, config };
    throw Object.assign(new Error('refusé'), { config, response: { status, data: body } });
  };
  return seen;
}

describe('session', () => {
  beforeEach(() => vi.unstubAllGlobals());

  it('survit à un rechargement et prévient les abonnés', async () => {
    const { session, data } = await reload();
    const listener = vi.fn();
    session.subscribe(listener);
    expect(session.get().user).toBeNull();

    session.open({ user: USER, token: 't1', expiresAt: inOneHour() });
    expect(listener).toHaveBeenCalledTimes(1);
    expect(session.get()).toBe(session.get()); // même objet : pas de rendu en boucle

    const again = await reload(Object.fromEntries(data));
    expect(again.session.get()).toMatchObject({ user: USER, token: 't1' });
  });

  it('ignore une session expirée ou illisible', async () => {
    const past = JSON.stringify({ user: USER, token: 't', expiresAt: '2020-01-01T00:00:00Z' });
    expect((await reload({ 'narsa.session': past })).session.get()).toMatchObject({ user: null, endedBy: 'expired' });
    expect((await reload({ 'narsa.session': '{oups' })).session.get()).toMatchObject({ user: null, endedBy: null });
  });

  it('se ferme à la déconnexion et efface le jeton', async () => {
    const { session, data } = await reload();
    session.open({ user: USER, token: 't1', expiresAt: inOneHour() });
    session.logout();
    expect(session.get()).toMatchObject({ user: null, token: null, endedBy: 'logout' });
    expect(data.size).toBe(0);
  });
});

describe('client HTTP', () => {
  beforeEach(() => vi.unstubAllGlobals());

  it('joint le jeton, seulement si quelqu’un est connecté', async () => {
    const { session, api } = await reload();
    const seen = respond(api, 200);
    await api.get('/x');
    session.open({ user: USER, token: 't1', expiresAt: inOneHour() });
    await api.get('/x');
    expect(seen).toEqual([undefined, 'Bearer t1']);
  });

  it('ferme la session quand le Backend refuse le jeton', async () => {
    const { session, api } = await reload();
    session.open({ user: USER, token: 't1', expiresAt: inOneHour() });
    respond(api, 401, { error: { code: 'NOT_AUTHENTICATED', message: '…' } });
    await expect(api.get('/x')).rejects.toMatchObject({ code: 'unauthorized', serverCode: 'NOT_AUTHENTICATED' });
    expect(session.get()).toMatchObject({ user: null, endedBy: 'expired' });
  });

  it('garde la session pour les autres refus et pour un ancien jeton', async () => {
    const { session, api } = await reload();
    session.open({ user: USER, token: 't1', expiresAt: inOneHour() });
    respond(api, 401, { error: { code: 'INVALID_CREDENTIALS' } });
    await expect(api.post('/auth/login')).rejects.toBeTruthy();
    respond(api, 403, { error: { code: 'FORBIDDEN' } });
    await expect(api.get('/admin/overview')).rejects.toBeTruthy();
    session.expire('ancien-jeton');
    expect(session.get().user).toEqual(USER);
  });
});
