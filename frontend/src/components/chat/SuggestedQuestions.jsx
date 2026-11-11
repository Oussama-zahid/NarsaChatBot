import { memo } from 'react';
import { ArrowUpRight } from 'lucide-react';

/** Questions suggérées : un clic remplit la zone de saisie (sans envoyer). */
function SuggestedQuestions({ questions, onSelect }) {
  return (
    <ul className="grid gap-2.5 sm:grid-cols-2">
      {questions.map((question, index) => (
        <li
          key={question}
          className={index === questions.length - 1 && questions.length % 2 === 1 ? 'sm:col-span-2' : undefined}
        >
          <button
            type="button"
            onClick={() => onSelect(question)}
            className="group flex h-full min-h-14 w-full items-center gap-3 rounded-xl border border-slate-200 bg-white px-4 py-3 text-start text-sm text-slate-700 shadow-xs transition-all duration-200 hover:-translate-y-0.5 hover:border-navy-200 hover:text-navy-900 hover:shadow-md hover:shadow-navy-900/5 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-navy-500 active:translate-y-0"
          >
            <span className="min-w-0 flex-1 leading-snug">{question}</span>
            <ArrowUpRight
              className="size-4 shrink-0 text-slate-300 transition group-hover:text-navy-600 rtl:-scale-x-100"
              aria-hidden="true"
            />
          </button>
        </li>
      ))}
    </ul>
  );
}

export default memo(SuggestedQuestions);
