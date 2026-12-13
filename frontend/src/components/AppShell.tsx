import { useEffect, useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useSummary, useSettings } from "../lib/queries";
import { useTheme } from "../theme/useTheme";
import { getLang, s, setLang } from "../strings";
import { SyncPill } from "./SyncPill";
import { SyncBanner } from "./SyncBanner";
import { CommandPalette } from "./CommandPalette";
import { ItemDrawer } from "../screens/ItemDrawer";

const icons: Record<string, string> = {
  home: "M3 11l9-8 9 8v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z",
  expiry: "M12 8v5l3 2M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0z",
  orders: "M6 6h15l-2 9H8zM6 6L5 3H2M9 20a1 1 0 1 0 0-2 1 1 0 0 0 0 2zM18 20a1 1 0 1 0 0-2 1 1 0 0 0 0 2z",
  stock: "M21 8l-9-5-9 5v8l9 5 9-5zM3 8l9 5 9-5M12 13v8",
  report: "M7 3h8l4 4v14H7zM15 3v4h4M10 12h6M10 16h6",
  assistant: "M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z",
  closing: "M4 6h16v12H4zM4 10h16M8 15h3",
  credit: "M16 11a4 4 0 1 0-8 0M4 20a8 8 0 0 1 16 0M12 14v3M10.5 15.5h3",
  dues: "M12 3v18M16 7H10a3 3 0 0 0 0 6h4a3 3 0 0 1 0 6H8",
};
export function Icon({ name }: { name: string }) {
  return <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={icons[name]} /></svg>;
}

const NAV = [
  { to: "/", key: "home", label: s.nav.home },
  { to: "/expiry", key: "expiry", label: s.nav.expiry },
  { to: "/orders", key: "orders", label: s.nav.orders },
  { to: "/stock", key: "stock", label: s.nav.stock },
  { to: "/report", key: "report", label: s.nav.report },
] as const;
export const MONEY_NAV = [
  { to: "/closing", key: "closing", label: s.nav.closing },
  { to: "/credit", key: "credit", label: s.nav.credit },
  { to: "/dues", key: "dues", label: s.nav.dues },
] as const;
// The phone shows summary views only: Home, Expiry, Orders and Assistant.
const TABS = [NAV[0], NAV[1], NAV[2], { to: "/assistant", key: "assistant", label: s.nav.assistant }] as const;

function Nav() {
  const { data } = useSummary();
  const badge: Record<string, number | undefined> = {
    expiry: data ? data.expiring_by_horizon["0"].batches + data.expiring_by_horizon["30"].batches : undefined,
    orders: data?.items_below_minimum,
  };
  return (
    <nav aria-label={s.navLabel} className="hidden w-60 shrink-0 flex-col gap-1 border-e border-line bg-surface px-3.5 py-5 md:flex md:sticky md:top-0 md:h-dvh">
      <div className="mb-3 flex items-center gap-3 px-2">
        <span className="grid size-10 place-items-center rounded-xl bg-brand text-onbrand"><Icon name="orders" /></span>
        <div><div className="text-base font-extrabold">{s.appName}</div><div className="text-xs text-muted">{s.appTagline}</div></div>
      </div>
      {NAV.map((n) => (
        <NavLink key={n.to} to={n.to} end={n.to === "/"}
          className={({ isActive }) => `flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-semibold ${isActive ? "bg-brand-soft text-brand" : "text-text hover:bg-surface2"}`}>
          <Icon name={n.key} />
          <span className="flex-1">{n.label}</span>
          {badge[n.key] ? <span className="rounded-full bg-danger-bg px-2 py-0.5 text-xs font-bold text-danger tabular-nums">{badge[n.key]}</span> : null}
        </NavLink>
      ))}
      <div className="mt-5 px-3 text-[11px] font-bold uppercase tracking-wider text-muted">{s.moneyGroup}</div>
      {MONEY_NAV.map((n) => (
        <NavLink key={n.to} to={n.to}
          className={({ isActive }) => `flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-semibold ${isActive ? "bg-brand-soft text-brand" : "text-text hover:bg-surface2"}`}>
          <Icon name={n.key} />
          <span className="flex-1">{n.label}</span>
        </NavLink>
      ))}
      <div className="mt-auto rounded-xl bg-brand-soft p-3.5 text-xs leading-relaxed"><strong className="text-brand">{s.readOnlyTitle}</strong> {s.readOnlyBody}</div>
    </nav>
  );
}

function BottomTabs() {
  return (
    <nav aria-label={s.tabBarLabel} className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-4 border-t border-line bg-surface pb-[env(safe-area-inset-bottom)] md:hidden">
      {TABS.map((n) => (
        <NavLink key={n.to} to={n.to} end={n.to === "/"}
          className={({ isActive }) => `flex min-h-14 flex-col items-center justify-center gap-0.5 text-[11px] font-semibold ${isActive ? "text-brand" : "text-muted"}`}>
          <Icon name={n.key} />{n.label}
        </NavLink>
      ))}
    </nav>
  );
}

function TopBar({ onSearch }: { onSearch: () => void }) {
  const { theme, toggle } = useTheme();
  const { data: settings } = useSettings();
  const owner = settings?.owner_name || s.userPlaceholderName;
  const pharmacy = settings?.pharmacy_name || s.userPlaceholderPharmacy;
  const initials = owner.replace(/[\[\]]/g, "").split(/\s+/).map((w) => w[0]).slice(0, 2).join("").toUpperCase();
  return (
    <header className="sticky top-0 z-20 flex flex-wrap items-center gap-3 border-b border-line bg-glass px-4 py-3 backdrop-blur-md md:px-8">
      <button type="button" onClick={onSearch}
        className="flex max-w-[520px] min-w-0 flex-1 basis-60 items-center gap-2.5 rounded-xl border border-line bg-surface px-3.5 py-2.5 text-start text-sm text-muted hover:bg-surface2">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true"><circle cx="11" cy="11" r="7" /><path d="M20 20l-3.5-3.5" /></svg>
        <span className="flex-1 truncate">{s.searchPlaceholder}</span>
        <kbd className="hidden rounded-md border border-line px-1.5 py-0.5 text-xs md:inline">{s.searchHint}</kbd>
      </button>
      <div className="ms-auto flex items-center gap-3">
        <SyncPill />
        <button type="button" onClick={() => setLang(getLang() === "ar" ? "en" : "ar")} aria-label={s.langSwitchTo} lang={getLang() === "ar" ? "en" : "ar"}
          className="grid h-10 min-w-10 place-items-center rounded-xl border border-line bg-surface px-2.5 text-sm font-semibold hover:bg-surface2">
          {s.langTargetName}
        </button>
        <button type="button" onClick={toggle} aria-label={theme === "dark" ? s.themeToLight : s.themeToDark}
          className="grid size-10 place-items-center rounded-xl border border-line bg-surface hover:bg-surface2">
          <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d={theme === "dark" ? "M12 3v2M12 19v2M5 12H3M21 12h-2M6 6l1.4 1.4M16.6 16.6L18 18M6 18l1.4-1.4M16.6 7.4L18 6M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z" : "M21 13A9 9 0 1 1 11 3a7 7 0 0 0 10 10z"} />
          </svg>
        </button>
        <div className="hidden items-center gap-2.5 sm:flex">
          <div className="grid size-10 place-items-center rounded-full bg-brand text-sm font-bold text-onbrand" aria-hidden="true">{initials || "OW"}</div>
          <div className="text-[13px] leading-tight"><div className="font-semibold">{owner}</div><div className="text-muted">{pharmacy}</div></div>
        </div>
      </div>
    </header>
  );
}

export function AppShell() {
  const [paletteOpen, setPaletteOpen] = useState(false);
  const navigate = useNavigate();
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); setPaletteOpen((o) => !o); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  return (
    <div className="min-h-dvh bg-bg text-text md:flex">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:start-3 focus:top-3 focus:z-[70] focus:rounded-lg focus:bg-brand focus:px-3 focus:py-2 focus:text-onbrand">{s.skipToContent}</a>
      <Nav />
      <div className="flex min-w-0 flex-1 flex-col pb-20 md:pb-0">
        <TopBar onSearch={() => setPaletteOpen(true)} />
        <SyncBanner />
        <main id="main" className="min-w-0 flex-1 p-4 md:p-8"><Outlet /></main>
      </div>
      <BottomTabs />
      <ItemDrawer />
      <CommandPalette open={paletteOpen} onOpenChange={setPaletteOpen} onGo={(to) => { setPaletteOpen(false); navigate(to); }} />
    </div>
  );
}
