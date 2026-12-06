import { Link } from "react-router-dom";
import Mark from "./Mark";

export default function AuthFrame({ title, lede, children, footer }) {
  return (
    <div className="grid min-h-dvh lg:grid-cols-[minmax(0,1.1fr)_minmax(420px,520px)]">
      <section className="hidden flex-col justify-between border-r border-line bg-paper px-14 py-12 lg:flex">
        <Link to="/" className="flex items-center gap-3">
          <Mark />
          <span className="text-[18px] font-medium tracking-[-0.03em]">HealthLens</span>
        </Link>
        <div className="max-w-md">
          <p className="text-[12px] font-medium uppercase tracking-[0.16em] text-quiet">Personal health record</p>
          <p className="mt-4 text-[2.5rem] font-medium leading-[1.1] tracking-[-0.045em]">
            Reports, meals, and water in one place.
          </p>
          <p className="mt-5 text-[16px] leading-7 text-quiet">
            Numbers appear after you save them. A missing meal, a missing lab value, and a missing device stay blank.
          </p>
        </div>
        <p className="text-[13px] text-quiet">Stored on this computer. Not a diagnosis.</p>
      </section>
      <main className="flex min-h-dvh flex-col justify-center px-6 py-16 sm:px-12">
        <div className="mx-auto w-full max-w-sm">
          <Link to="/" className="mb-8 flex items-center gap-2 lg:hidden">
            <Mark className="h-6 w-6" />
            <span className="text-[16px] font-medium">HealthLens</span>
          </Link>
          <h1 className="text-[2rem] font-medium tracking-[-0.04em]">{title}</h1>
          <p className="mt-3 text-[15px] leading-7 text-quiet">{lede}</p>
          {children}
          <div className="mt-8 text-[14px] text-quiet">{footer}</div>
        </div>
      </main>
    </div>
  );
}
