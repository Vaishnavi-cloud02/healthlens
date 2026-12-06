import { useEffect, useRef, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { CircleUser } from "lucide-react";
import { navigation, titleForPath } from "../navigation";
import { useAuth } from "../context/AuthContext";
import { useApiHealth } from "../hooks/useApiHealth";
import { useDocumentTitle } from "../hooks/useDocumentTitle";
import { useMediaQuery } from "../hooks/useMediaQuery";
import { serviceLines } from "../utils/serviceCopy";
import Mark from "../components/Mark";
import Sidebar from "../components/Sidebar";

export default function AppShell() {
  const location = useLocation();
  const isDesktop = useMediaQuery("(min-width: 1024px)");
  const [open, setOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const closeRef = useRef(null);
  const { user, signOut } = useAuth();
  const health = useApiHealth();
  const lines = serviceLines(health);
  const section = titleForPath(location.pathname);

  useDocumentTitle(section ? `${section} · HealthLens` : "HealthLens");

  useEffect(() => {
    setOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    if (!open || isDesktop) return undefined;
    function onKeyDown(event) {
      if (event.key === "Escape") setOpen(false);
    }
    document.addEventListener("keydown", onKeyDown);
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    closeRef.current?.focus();
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      document.body.style.overflow = previousOverflow;
    };
  }, [open, isDesktop]);

  return (
    <div className="min-h-dvh bg-canvas text-ink">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:bg-paper focus:px-3 focus:py-2"
      >
        Skip to content
      </a>
      <div className={`lg:grid lg:min-h-dvh ${collapsed ? "lg:grid-cols-[76px_minmax(0,1fr)]" : "lg:grid-cols-[248px_minmax(0,1fr)]"}`}>
        <Sidebar
          open={open}
          isDesktop={isDesktop}
          collapsed={collapsed}
          onToggle={() => setCollapsed((value) => !value)}
          onClose={() => setOpen(false)}
          closeRef={closeRef}
          lines={lines}
          account={user?.name || user?.email || ""}
          onSignOut={signOut}
        />
        <div className="min-w-0">
          <header className="sticky top-0 z-20 hidden h-16 items-center justify-between border-b border-line bg-canvas/80 px-8 backdrop-blur lg:flex lg:px-14">
            <p className="text-[15px] font-medium tracking-[-0.02em]">{section || "HealthLens"}</p>
            <p className="text-[14px] text-quiet">{user?.name || user?.email}</p>
          </header>
          <header className="sticky top-0 z-20 flex h-14 items-center gap-3 border-b border-line bg-canvas/90 px-4 backdrop-blur lg:hidden">
            <Mark className="h-6 w-6" />
            <span className="min-w-0 flex-1 truncate text-[15px] font-medium tracking-[-0.02em]">{section || "HealthLens"}</span>
            <NavLink to="/profile" className="inline-flex h-10 w-10 items-center justify-center" aria-label="Profile">
              <CircleUser size={18} strokeWidth={1.5} aria-hidden="true" />
            </NavLink>
          </header>
          <main id="main" className="mx-auto w-full max-w-[1180px] px-5 py-8 pb-24 sm:px-8 lg:px-14 lg:py-12 lg:pb-12">
            <Outlet context={health} />
          </main>
          <nav className="fixed inset-x-0 bottom-0 z-20 grid grid-cols-5 border-t border-line bg-[#0b1520]/95 px-1 py-1 backdrop-blur lg:hidden" aria-label="Mobile">
            {navigation.map((item) => (
              <MobileLink key={item.to} to={item.to} label={item.short} icon={item.icon} end={item.end} />
            ))}
          </nav>
        </div>
      </div>
    </div>
  );
}

function MobileLink({ to, label, icon: Icon, end }) {
  return (
    <NavLink
      to={to}
      end={end}
      className={({ isActive }) => `flex flex-col items-center gap-0.5 py-1 text-[11px] ${isActive ? "font-medium text-ink" : "text-quiet"}`}
    >
      <Icon size={18} aria-hidden="true" />
      {label}
    </NavLink>
  );
}
