import { cn } from '@/utils/cn';

/** Carte titrée du tableau de bord. */
export default function Card({ title, subtitle, className, children }) {
  return (
    <section className={cn('rounded-2xl border border-slate-200 bg-white p-5', className)}>
      <h2 className="text-[15px] font-semibold text-navy-950">{title}</h2>
      {subtitle && <p className="mt-0.5 text-xs text-slate-500">{subtitle}</p>}
      <div className="mt-4">{children}</div>
    </section>
  );
}

/** Chiffre clé : libellé, valeur, précision facultative. */
export function StatTile({ label, value, detail }) {
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-4">
      <p className="text-xs font-medium text-slate-500">{label}</p>
      <p className="mt-1.5 text-2xl font-semibold tracking-tight text-navy-950">{value}</p>
      {detail && <p className="mt-0.5 text-xs text-slate-500">{detail}</p>}
    </div>
  );
}
