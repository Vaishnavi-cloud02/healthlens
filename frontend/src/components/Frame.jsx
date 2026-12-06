export function Notice({ children }) {
  if (!children) return null;
  return <p className="mt-4 max-w-2xl text-[14px] leading-6 text-quiet">{children}</p>;
}

export function Sheet({ className = "", children }) {
  return <section className={`rounded-2xl border border-line bg-paper shadow-[0_1px_2px_rgba(27,42,58,0.05)] ${className}`}>{children}</section>;
}

export function Metric({ label, value, detail }) {
  return (
    <div className="min-w-0 px-1 py-1">
      <p className="text-[12px] font-medium uppercase tracking-[0.14em] text-quiet">{label}</p>
      <p className="mt-3 truncate text-[1.75rem] font-medium tabular-nums tracking-[-0.04em] text-ink">{value}</p>
      <p className="mt-1 text-[13px] leading-5 text-quiet">{detail}</p>
    </div>
  );
}

export function SectionTitle({ children, action }) {
  return (
    <div className="flex items-baseline justify-between gap-4">
      <h2 className="text-[12px] font-medium uppercase tracking-[0.16em] text-quiet">{children}</h2>
      {action}
    </div>
  );
}
