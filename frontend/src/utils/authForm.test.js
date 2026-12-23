import { describe, expect, it } from 'vitest';
import { landingPath, validateAuthForm } from './authForm';

const VALID = { fullName: 'Sara Alami', email: 'sara@example.ma', password: 'motdepasse', role: 'citizen', adminCode: '' };

describe('validateAuthForm', () => {
  it('accepte un formulaire complet', () => {
    expect(validateAuthForm('register', VALID)).toEqual({});
    expect(validateAuthForm('login', { ...VALID, password: 'x' })).toEqual({});
  });

  it.each(['', 'sara', 'sara@', '@example.ma', 'sara@example', 'a@b@c.ma', 'sa ra@example.ma', 'sara@.ma'])(
    'refuse l’adresse « %s »',
    (email) => expect(validateAuthForm('login', { ...VALID, email })).toEqual({ email: 'email' }),
  );

  it('signale chaque champ invalide de l’inscription', () => {
    const empty = { fullName: ' ', email: '', password: 'court', role: 'admin', adminCode: ' ' };
    expect(Object.keys(validateAuthForm('register', empty)).sort()).toEqual(['adminCode', 'email', 'fullName', 'password']);
  });

  it('ne demande le code qu’aux administrateurs', () => {
    expect(validateAuthForm('register', { ...VALID, role: 'admin' })).toEqual({ adminCode: 'adminCode' });
  });
});

describe('landingPath', () => {
  it('ouvre l’espace du compte, ou la page demandée avant la connexion', () => {
    expect(landingPath({ role: 'citizen' }, undefined)).toBe('/');
    expect(landingPath({ role: 'admin' }, '/')).toBe('/admin');
    expect(landingPath({ role: 'admin' }, '/c/conv_1')).toBe('/c/conv_1');
  });
});
