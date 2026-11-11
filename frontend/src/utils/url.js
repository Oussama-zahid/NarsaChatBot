const SAFE_PROTOCOLS = new Set(['http:', 'https:', 'mailto:', 'tel:']);

/**
 * Renvoie l'URL si son protocole est sûr, sinon null.
 * Bloque notamment javascript:, data: et vbscript: dans le contenu reçu de l'API.
 */
export function safeUrl(value) {
  if (typeof value !== 'string' || value.trim() === '') return null;
  const url = value.trim();
  // Liens relatifs et ancres : autorisés
  if (url.startsWith('/') || url.startsWith('#')) return url;
  try {
    const parsed = new URL(url);
    return SAFE_PROTOCOLS.has(parsed.protocol) ? url : null;
  } catch {
    return null;
  }
}

/** Lien externe (ouvert dans un nouvel onglet) ? */
export function isExternalUrl(url) {
  return /^https?:\/\//i.test(url);
}

/** Nom de domaine lisible : « www.exemple.ma ». */
export function hostnameOf(url) {
  try {
    return new URL(url).hostname;
  } catch {
    return '';
  }
}
