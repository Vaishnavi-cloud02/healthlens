import { NavLink } from "react-router-dom";
import { PanelLeftClose, PanelLeftOpen, X } from "lucide-react";
import { navigation } from "../navigation";
import Mark from "./Mark";

export default function Sidebar({ open, isDesktop, collapsed, onToggle, onClose, closeRef, lines, account, onSignOut }) {
  const compact = Boolean(isDesktop && collapsed);
  return (
    <>
      {open && !isDesktop ? (
        <button
          type="button"
          className="fixed inset-0 z-30 bg-ink/30 lg:hidden"
          aria-label="Close navigation"
          onClick={onClose}
        />
      ) : null}
      <aside
        id="app-navigation"
        inert={!isDesktop && !open ? true : undefined}
        className={`fixed inset-y-0 left-0 z-40 flex h-dvh shrink-0 flex-col border-r border-line bg-paper transition-[width,transform] lg:sticky lg:top-0 lg:translate-x-0 ${
          compact ? "w-[76px]" : "w-[248px]"
        } ${open ? "translate-x-0" : "-translate-x-full"}`}
      >
        <div className={`flex pt-5 ${compact ? "flex-col items-center gap-2 px-2" : "items-center justify-between px-4"}`}>
          <NavLink to="/" end onClick={onClose} className="flex items-center gap-2.5 rounded-xl px-1 py-1" title="HealthLens">
            <Mark />
            {compact ? null : <span className="text-[16px] font-semibold tracking-[-0.02em] text-ink">HealthLens</span>}
          </NavLink>
          <button
            ref={closeRef}
            type="button"
            className="inline-flex h-10 w-10 items-center justify-center text-ink lg:hidden"
            aria-label="Close menu"
            onClick={onClose}
          >
            <X size={18} strokeWidth={1.75} aria-hidden="true" />
          </button>
          {isDesktop ? (
            <button
              type="button"
              className="inline-flex h-9 w-9 items-center justify-center rounded-xl text-quiet hover:bg-wash"
              aria-label={compact ? "Expand sidebar" : "Collapse sidebar"}
              onClick={onToggle}
            >
              {compact ? <PanelLeftOpen size={18} /> : <PanelLeftClose size={18} />}
            </button>
          ) : null}
        </div>

        <nav className="mt-6 flex-1 overflow-y-auto px-3 pb-6" aria-label="Primary">
          <ul className="grid gap-0.5">
            {navigation.map((item) => {
              const Icon = item.icon;
              return (
                <li key={item.to}>
                  <NavLink
                    to={item.to}
                    end={item.end}
                    title={item.label}
                    onClick={onClose}
                    className={({ isActive }) =>
                      [
                        "flex items-center gap-3 rounded-xl px-3 py-2 text-[14.5px] leading-5",
                        compact ? "justify-center px-0" : "",
                        isActive ? "bg-wash font-medium text-ink" : "text-quiet hover:bg-canvas hover:text-ink",
                      ].join(" ")
                    }
                  >
                    <Icon size={18} strokeWidth={1.75} aria-hidden="true" />
                    {compact ? <span className="sr-only">{item.label}</span> : item.label}
                  </NavLink>
                </li>
              );
            })}
          </ul>
        </nav>

        <div className={`border-t border-line py-4 ${compact ? "px-2 text-center" : "px-4"}`}>
          <NavLink to="/profile" title="Profile" onClick={onClose} className={`flex items-center gap-3 rounded-xl ${compact ? "justify-center" : ""}`}>
            <span className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-wash text-[13px] font-semibold text-sage-deep">
              {(account || "H").slice(0, 1).toUpperCase()}
            </span>
            {compact ? null : (
              <div className="min-w-0">
                <p className="truncate text-[14px] font-medium">{account || "Account"}</p>
                <p className="truncate text-[12px] text-quiet">{lines.service}</p>
              </div>
            )}
          </NavLink>
          {!compact && lines.database ? <p className="mt-2 text-[12px] leading-5 text-quiet">{lines.database}</p> : null}
          {onSignOut ? (
            <button type="button" className="mt-3 text-[13px] text-sage-deep" onClick={onSignOut}>
              {compact ? "Out" : "Sign out"}
            </button>
          ) : null}
        </div>
      </aside>
    </>
  );
}
