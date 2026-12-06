export default function PageHeader({ eyebrow, title, lede }) {
  return (
    <header className="max-w-3xl">
      {eyebrow ? <p className="text-[12px] font-medium uppercase tracking-[0.16em] text-quiet">{eyebrow}</p> : null}
      <h1 className={`text-balance text-[1.85rem] font-medium leading-[1.15] tracking-[-0.03em] text-ink sm:text-[2.15rem] ${eyebrow ? "mt-2" : ""}`}>
        {title}
      </h1>
      {lede ? <p className="mt-4 max-w-2xl text-[16px] leading-7 text-quiet">{lede}</p> : null}
    </header>
  );
}
