import fr from './locales/fr';

/**
 * Langues disponibles.
 * Exemple pour l'arabe (RTL) :
 *   import ar from './locales/ar';
 *   ar: { label: 'العربية', dir: 'rtl', dateLocale: 'ar-MA', messages: ar },
 *
 * Les composants utilisent des classes Tailwind « logiques » (ms-, me-, ps-, pe-,
 * start-, end-, text-start…) : la mise en page s'inverse automatiquement en RTL.
 */
export const LOCALES = {
  fr: { label: 'Français', dir: 'ltr', dateLocale: 'fr-FR', messages: fr },
};

export const DEFAULT_LOCALE = 'fr';
