"use client";
// Responsive shell (v2 Ledger, owner-approved). One navigation is visible per breakpoint so tab order always matches
// the visual order: a glass pill in the header from 768 px, a five-tab glass bar after the content on phones
// (Home, Knowledge, Ask, Research, More; this supersedes the earlier four-tab rule). Saved browsing (the former All
// posts, GitHub Stars and Review) is not a primary destination: Home's tiles, Search and contextual links lead there.
// Search library opens from the header button or Ctrl/Cmd+K. The theme follows the system; the switch overrides it
// for this session only (nothing is stored, D-57).
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { GlobalSearch } from "./global-search";
import { DataIcon, GraphIcon, HomeIcon, ImportIcon, MoonIcon, MoreIcon, ResearchIcon, SearchIcon, SparkIcon, SunIcon } from "./icons";
import { Mark, Wordmark } from "./logo";

type NavLink = { href: string; label: string; Icon: (p: { className?: string }) => ReactNode };

const PRIMARY: NavLink[] = [
  { href: "/", label: "Home", Icon: HomeIcon },
  { href: "/knowledge", label: "Knowledge", Icon: GraphIcon },
  { href: "/ask", label: "Ask", Icon: SparkIcon },
  { href: "/research", label: "Research", Icon: ResearchIcon },
];
const SECONDARY: NavLink[] = [
  { href: "/import", label: "Import", Icon: ImportIcon },
  { href: "/data-controls", label: "Data", Icon: DataIcon },
];

function isActive(pathname: string, href: string) {
  if (href === "/") {
    return pathname === "/" || ["/home", "/library", "/items/", "/github/", "/topics/"].some((p) => pathname.startsWith(p));
  }
  if (href === "/data-controls") return pathname.startsWith(href) || pathname.startsWith("/ai-spending");
  return pathname.startsWith(href);
}

function useTheme() {
  const [override, setOverride] = useState<"light" | "dark" | null>(null);
  const [systemDark, setSystemDark] = useState(false);
  useEffect(() => {
    const query = window.matchMedia("(prefers-color-scheme: dark)");
    const sync = () => setSystemDark(query.matches);
    sync();
    query.addEventListener("change", sync);
    return () => query.removeEventListener("change", sync);
  }, []);
  useEffect(() => {
    if (override) document.documentElement.dataset.theme = override;
    else delete document.documentElement.dataset.theme;
  }, [override]);
  const dark = override ? override === "dark" : systemDark;
  return { dark, toggle: () => setOverride(dark ? "light" : "dark") };
}

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const previous = useRef(pathname);
  const [searchOpen, setSearchOpen] = useState(false);
  const [moreOpen, setMoreOpen] = useState(false);
  const more = useRef<HTMLDivElement>(null);
  const { dark, toggle } = useTheme();
  const closeSearch = useCallback(() => setSearchOpen(false), []);

  // After a route change, keyboard focus starts at the new page's content instead of staying in the navigation.
  useEffect(() => {
    if (previous.current === pathname) return;
    previous.current = pathname;
    setMoreOpen(false);
    const main = document.getElementById("main");
    // A page that already placed focus (for example the unlock token field) keeps it.
    if (!main || (main.contains(document.activeElement) && document.activeElement !== main)) return;
    main.focus({ preventScroll: true });
  }, [pathname]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setSearchOpen(true);
      }
      if (event.key === "Escape") setMoreOpen(false);
    };
    const onPointer = (event: PointerEvent) => {
      if (more.current && !more.current.contains(event.target as Node)) setMoreOpen(false);
    };
    window.addEventListener("keydown", onKey);
    document.addEventListener("pointerdown", onPointer);
    return () => { window.removeEventListener("keydown", onKey); document.removeEventListener("pointerdown", onPointer); };
  }, []);

  const pill = (link: NavLink, compact: boolean) => {
    const active = isActive(pathname, link.href);
    return (
      <li key={link.href}>
        <Link href={link.href} prefetch={false} aria-current={active ? "page" : undefined} aria-label={compact ? link.label : undefined}
          className={`flex min-h-11 min-w-11 items-center justify-center gap-2 whitespace-nowrap rounded-full px-2.5 text-base font-medium lg:px-4 ${active ? "bg-inverse text-on-inverse" : "text-ink-2 hover:bg-accent-soft hover:text-ink"}`}>
          <link.Icon className="size-5 shrink-0" />
          <span className={compact ? "hidden xl:inline" : ""}>{link.label}</span>
        </Link>
      </li>
    );
  };
  const ThemeIcon = dark ? SunIcon : MoonIcon;
  const themeLabel = dark ? "Use the day theme" : "Use the night theme";

  return (
    <>
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded-md focus:bg-surface focus:px-4 focus:py-3 focus:shadow-lg">
        Skip to content
      </a>
      <header className="sticky top-0 z-30 border-b border-line bg-canvas/85 backdrop-blur-md md:border-0 md:bg-transparent md:backdrop-blur-none">
        <div className="mx-auto flex max-w-7xl items-center gap-2 px-4 py-2 md:px-6 md:py-3 lg:gap-3 lg:px-8">
          <Link href="/" prefetch={false} aria-label="Chitragupta, Home" className="flex min-h-11 min-w-11 shrink-0 items-center justify-center gap-2.5 rounded-md text-ink">
            <Mark />
            <Wordmark className="max-xs:hidden md:hidden lg:inline" />
          </Link>
          <nav aria-label="Primary" className="glass hidden rounded-full p-1 md:block">
            <ul className="flex items-center gap-2">
              {PRIMARY.map((link) => pill(link, false))}
              <li aria-hidden="true" className="h-6 w-px bg-line" />
              {SECONDARY.map((link) => pill(link, true))}
            </ul>
          </nav>
          <span className="flex-1" />
          <button type="button" onClick={() => setSearchOpen(true)} aria-haspopup="dialog" aria-label="Search library"
            className="inline-flex min-h-11 min-w-11 shrink-0 items-center justify-center gap-2 rounded-md border border-edge bg-surface px-3 text-base text-ink-2 shadow-sm hover:text-ink">
            <SearchIcon className="size-5 shrink-0" />
            <span className="hidden xl:inline">Search library</span>
            <kbd className="hidden rounded-sm border border-line px-1.5 font-sans text-sm text-ink-3 xl:inline">Ctrl K</kbd>
          </button>
          <button type="button" onClick={toggle} aria-label={themeLabel} title={themeLabel}
            className="hidden size-11 shrink-0 items-center justify-center rounded-md text-ink-2 hover:bg-accent-soft hover:text-ink md:inline-flex">
            <ThemeIcon />
          </button>
        </div>
      </header>
      <main id="main" tabIndex={-1} className="mx-auto w-full max-w-7xl px-4 pb-32 pt-3 outline-none md:px-6 md:pb-12 lg:px-8">
        {children}
      </main>
      {/* Phones: five tabs after the content, clear of the home indicator. */}
      <nav aria-label="Primary" className="pb-safe fixed inset-x-2 bottom-2 z-30 md:hidden">
        <div ref={more} className="relative">
          {moreOpen ? (
            <div id="more-menu" className="glass absolute inset-x-0 bottom-full mb-2 flex flex-col gap-2 rounded-lg bg-surface p-2" data-testid="more-menu">
              {SECONDARY.map(({ href, label, Icon }) => (
                <Link key={href} href={href} prefetch={false} aria-current={isActive(pathname, href) ? "page" : undefined}
                  className={`flex min-h-12 items-center gap-3 rounded-md px-3 font-medium text-ink hover:bg-accent-soft ${isActive(pathname, href) ? "bg-accent-soft" : ""}`}>
                  <Icon />{label === "Data" ? "Data controls" : label}
                </Link>
              ))}
              <button type="button" onClick={() => { toggle(); setMoreOpen(false); }}
                className="flex min-h-12 items-center gap-3 rounded-md px-3 text-left font-medium text-ink hover:bg-accent-soft">
                <ThemeIcon />{dark ? "Day theme" : "Night theme"}
              </button>
            </div>
          ) : null}
          <ul className="glass flex gap-2 rounded-lg bg-surface p-1.5">
            {PRIMARY.map(({ href, label, Icon }) => {
              const active = isActive(pathname, href);
              return (
                <li key={href} className="flex flex-1">
                  <Link href={href} prefetch={false} aria-current={active ? "page" : undefined}
                    className={`flex min-h-13 flex-1 flex-col items-center justify-center gap-0.5 rounded-md text-sm font-medium ${active ? "bg-inverse text-on-inverse" : "text-ink-2 hover:text-ink"}`}>
                    <Icon />
                    <span>{label}</span>
                  </Link>
                </li>
              );
            })}
            <li className="flex flex-1">
              <button type="button" aria-expanded={moreOpen} aria-controls="more-menu" onClick={() => setMoreOpen((o) => !o)}
                className={`flex min-h-13 flex-1 flex-col items-center justify-center gap-0.5 rounded-md text-sm font-medium ${SECONDARY.some((s) => isActive(pathname, s.href)) ? "bg-inverse text-on-inverse" : "text-ink-2 hover:text-ink"}`}>
                <MoreIcon />
                <span>More</span>
              </button>
            </li>
          </ul>
        </div>
      </nav>
      <GlobalSearch open={searchOpen} onClose={closeSearch} />
    </>
  );
}
