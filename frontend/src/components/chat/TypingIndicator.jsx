import { useTranslation } from '@/hooks/useTranslation';
import AssistantAvatar from './AssistantAvatar';

/** Indicateur « l'assistant rédige une réponse ». */
export default function TypingIndicator() {
  const { t } = useTranslation();
  return (
    <li className="flex animate-fade-in gap-3" role="status">
      <AssistantAvatar className="mt-0.5 hidden sm:block" />
      <div className="flex items-center gap-3 rounded-2xl rounded-ss-md border border-slate-200/80 bg-white px-4 py-3.5 shadow-xs">
        <span className="flex items-center gap-1" aria-hidden="true">
          {[0, 160, 320].map((delay) => (
            <span
              key={delay}
              className="size-2 animate-typing rounded-full bg-navy-500"
              style={{ animationDelay: `${delay}ms` }}
            />
          ))}
        </span>
        <span className="text-sm text-slate-500">{t('chat.typing')}</span>
      </div>
    </li>
  );
}
