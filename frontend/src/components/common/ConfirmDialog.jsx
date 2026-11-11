import { useEffect, useId, useRef } from 'react';
import { TriangleAlert } from 'lucide-react';
import { useTranslation } from '@/hooks/useTranslation';
import Button from './Button';

/**
 * Boîte de confirmation modale basée sur <dialog> :
 * gestion native du focus, de la touche Échap et de l'accessibilité.
 */
export default function ConfirmDialog({ open, title, description, confirmLabel, onConfirm, onCancel, loading = false }) {
  const { t } = useTranslation();
  const ref = useRef(null);
  const titleId = useId();
  const descId = useId();

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  }, [open]);

  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      aria-describedby={descId}
      onCancel={(e) => {
        e.preventDefault();
        if (!loading) onCancel();
      }}
      onClick={(e) => {
        // Clic sur l'arrière-plan
        if (e.target === ref.current && !loading) onCancel();
      }}
      className="m-auto w-[calc(100%-2rem)] max-w-md rounded-2xl bg-white p-0 text-slate-800 shadow-2xl shadow-navy-950/20 open:animate-slide-up"
    >
      {open && (
        <div className="p-6">
          <div className="flex items-start gap-4">
            <div className="grid size-11 shrink-0 place-items-center rounded-xl bg-red-50 text-red-600">
              <TriangleAlert className="size-5" aria-hidden="true" />
            </div>
            <div className="min-w-0">
              <h2 id={titleId} className="text-base font-semibold text-navy-950">
                {title}
              </h2>
              <p id={descId} className="mt-1.5 text-sm leading-relaxed break-words text-slate-600">
                {description}
              </p>
            </div>
          </div>
          <div className="mt-6 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
            <Button variant="secondary" onClick={onCancel} disabled={loading} autoFocus>
              {t('common.cancel')}
            </Button>
            <Button variant="danger" onClick={onConfirm} loading={loading}>
              {confirmLabel}
            </Button>
          </div>
        </div>
      )}
    </dialog>
  );
}
