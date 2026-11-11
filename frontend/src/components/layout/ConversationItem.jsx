import { memo } from 'react';
import { NavLink } from 'react-router';
import { Trash2 } from 'lucide-react';
import { useTranslation } from '@/hooks/useTranslation';
import { cn } from '@/utils/cn';
import { formatFullDate, formatLastActivity } from '@/utils/formatDate';

/** Élément de l'historique : titre, date de dernière activité, suppression. */
function ConversationItem({ conversation, isActive, onSelect, onDelete }) {
  const { t, dateLocale } = useTranslation();
  const title = conversation.title || t('conversation.untitled');

  return (
    <li className="group relative">
      <NavLink
        to={`/c/${conversation.id}`}
        onClick={onSelect}
        aria-current={isActive ? 'page' : undefined}
        className={cn(
          // Mobile : place réservée au bouton de suppression toujours visible ;
          // ordinateur : le bouton remplace la date au survol
          'flex min-h-11 items-center gap-2 rounded-lg py-2 ps-3 pe-11 text-sm transition-colors lg:pe-3',
          'focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-navy-300',
          isActive ? 'bg-white/[0.12] text-white' : 'text-navy-100 hover:bg-white/[0.06] hover:text-white',
        )}
      >
        {isActive && (
          <span className="absolute inset-y-2 start-0 w-[3px] rounded-full bg-navy-300" aria-hidden="true" />
        )}
        <span className="min-w-0 flex-1 truncate">{title}</span>
        <time
          dateTime={conversation.updatedAt}
          title={formatFullDate(conversation.updatedAt, dateLocale)}
          className={cn(
            'shrink-0 text-[11px] tabular-nums transition-opacity',
            isActive ? 'text-navy-200' : 'text-navy-400',
            'lg:group-focus-within:opacity-0 lg:group-hover:opacity-0',
          )}
        >
          {formatLastActivity(conversation.updatedAt, dateLocale)}
        </time>
      </NavLink>

      <button
        type="button"
        onClick={() => onDelete(conversation)}
        aria-label={t('sidebar.delete', { title })}
        title={t('conversation.deleteConfirm')}
        className={cn(
          'absolute end-1 top-1/2 grid size-9 -translate-y-1/2 place-items-center rounded-lg text-navy-300 transition',
          'hover:bg-red-500/15 hover:text-red-300 focus-visible:opacity-100 focus-visible:outline-2 focus-visible:outline-navy-300',
          // Toujours visible au toucher ; au survol / focus sur ordinateur
          'opacity-100 lg:opacity-0 lg:group-focus-within:opacity-100 lg:group-hover:opacity-100',
        )}
      >
        <Trash2 className="size-4" aria-hidden="true" />
      </button>
    </li>
  );
}

export default memo(ConversationItem);
