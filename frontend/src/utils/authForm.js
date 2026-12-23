/** Contrôles du formulaire de connexion / inscription, alignés sur backend/app/schemas/auth.py. */
export const PASSWORD_MIN_LENGTH = 8;
export const PASSWORD_MAX_LENGTH = 128;

function isEmail(value) {
  const [local, domain, ...rest] = value.trim().split('@');
  return Boolean(local && domain) && rest.length === 0 && !/\s/.test(value.trim()) && /[^.]\.[^.]/.test(domain);
}

/**
 * Champs en erreur : { champ: clé i18n sous « auth.fieldErrors » }. Objet vide si tout est valide.
 * @param {'login' | 'register'} mode
 */
export function validateAuthForm(mode, { fullName, email, password, role, adminCode }) {
  const errors = {};
  if (!isEmail(email)) errors.email = 'email';
  if (mode === 'login') {
    if (!password) errors.password = 'passwordRequired';
    return errors;
  }
  if (fullName.trim().length < 2) errors.fullName = 'fullName';
  if (password.length < PASSWORD_MIN_LENGTH) errors.password = 'passwordLength';
  if (role === 'admin' && !adminCode.trim()) errors.adminCode = 'adminCode';
  return errors;
}

/** Page à ouvrir après la connexion : celle demandée, sinon l'espace du compte. */
export function landingPath(user, requested) {
  if (requested && requested !== '/') return requested;
  return user.role === 'admin' ? '/admin' : '/';
}
