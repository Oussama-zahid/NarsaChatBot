import { createContext, useCallback, useEffect, useMemo, useState } from 'react';
import { DEFAULT_LOCALE, LOCALES } from './config';
import { storage } from '@/utils/storage';

const STORAGE_KEY = 'narsa.locale';

// eslint-disable-next-line react-refresh/only-export-components
export const I18nContext = createContext(null);

function resolve(messages, key) {
  return key.split('.').reduce((node, part) => (node == null ? undefined : node[part]), messages);
}

function interpolate(text, params) {
  if (!params) return text;
  return text.replace(/\{\{(\w+)\}\}/g, (_, name) => (params[name] ?? '').toString());
}

export function I18nProvider({ children }) {
  const [locale, setLocale] = useState(() => {
    const saved = storage.get(STORAGE_KEY);
    return saved && LOCALES[saved] ? saved : DEFAULT_LOCALE;
  });

  const current = LOCALES[locale];

  // Synchronise <html lang dir> : indispensable au support RTL
  useEffect(() => {
    document.documentElement.lang = locale;
    document.documentElement.dir = current.dir;
    storage.set(STORAGE_KEY, locale);
  }, [locale, current.dir]);

  /** t('chat.send') ou t('sidebar.noResults', { query }) — renvoie la clé si absente. */
  const t = useCallback(
    (key, params) => {
      const value = resolve(current.messages, key) ?? resolve(LOCALES[DEFAULT_LOCALE].messages, key);
      if (typeof value === 'string') return interpolate(value, params);
      return value ?? key;
    },
    [current],
  );

  const value = useMemo(
    () => ({ t, locale, dir: current.dir, dateLocale: current.dateLocale, setLocale, locales: LOCALES }),
    [t, locale, current],
  );

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}
