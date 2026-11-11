import { useContext } from 'react';
import { I18nContext } from '@/i18n/I18nContext';

/** Accès aux traductions : const { t, dir, dateLocale } = useTranslation(); */
export function useTranslation() {
  const ctx = useContext(I18nContext);
  if (!ctx) throw new Error('useTranslation doit être utilisé dans <I18nProvider>.');
  return ctx;
}
