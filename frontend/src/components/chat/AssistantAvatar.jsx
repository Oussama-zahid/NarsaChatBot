import { cn } from '@/utils/cn';

/** Avatar de l'assistant (décoratif). */
export default function AssistantAvatar({ className }) {
  return (
    <img
      src="/logo.svg"
      alt=""
      width="32"
      height="32"
      className={cn('size-8 shrink-0 rounded-[9px] shadow-sm ring-1 ring-navy-900/5', className)}
    />
  );
}
