"use client";
// Responsive shell. One navigation is visible per breakpoint so tab order always matches the
// visual order: bottom bar after the content on phones, header tabs on tablets, a 240 px sidebar on desktop.
// Home (topics), All posts, Review and Ask are primary; Research, Import and Data are secondary (header links on
// phones, a separate group on larger screens), so the phone bar never holds more than four destinations (the
// four-tab mobile navigation of phase2-plan amendment A1). Learning happens inside each post (Learn); the retired offline
// learning pages are not in the navigation. AI spending is reached from Data controls. Knowledge (D-78) is primary on
// tablets and desktops; the phone bar and header have no room for an eighth destination at 320-390 px, so on phones
// it is reached from Home's Knowledge card (and from concept links on item pages).
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, type ReactNode } from "react";
import { DataIcon, GraphIcon, HomeIcon, ImportIcon, InboxIcon, LibraryIcon, SearchIcon, SparkIcon } from "./icons";

type NavLink = { href: string; label: string; Icon: (p: { className?: string }) => ReactNode };

const PRIMARY: NavLink[] = [
  { href: "/", label: "Home", Icon: HomeIcon },
  { href: "/library", label: "All posts", Icon: LibraryIcon },
  { href: "/home/review", label: "Review", Icon: InboxIcon },
  { href: "/ask", label: "Ask", Icon: SparkIcon },
];
/** Tablet tabs and the desktop sidebar only (see the header comment). */
const PRIMARY_WIDE: NavLink[] = [...PRIMARY, { href: "/knowledge", label: "Knowledge", Icon: GraphIcon }];
const SECONDARY: NavLink[] = [
  { href: "/research", label: "Research", Icon: SearchIcon },
  { href: "/import", label: "Import", Icon: ImportIcon },
  { href: "/data-controls", label: "Data", Icon: DataIcon },
];

function isActive(pathname: string, href: string) {
  if (href === "/") return pathname === "/" || pathname.startsWith("/home/map") || pathname.startsWith("/topics/");
  if (href === "/data-controls") return pathname.startsWith(href) || pathname.startsWith("/ai-spending");
  if (href === "/library") return pathname.startsWith("/library") || pathname.startsWith("/items/");
  return pathname.startsWith(href);
}

function Brand() {
  return (
    <Link href="/" prefetch={false} className="inline-flex min-h-11 items-center gap-2.5 rounded-md text-ink">
      <span aria-hidden="true" className="flex size-8 items-center justify-center rounded-full bg-accent font-serif text-base font-semibold text-on-accent">C</span>
      {/* Below 360 px the phone header needs the room for its three links: only the mark shows, the name stays readable to assistive technology. */}
      <span className="font-serif text-lg font-semibold max-xs:sr-only">Chitragupta</span>
    </Link>
  );
}

function NavLinks({ layout, links, labelledBy }: { layout: "sidebar" | "tabs" | "bar" | "compact"; links: NavLink[]; labelledBy?: string }) {
  const pathname = usePathname();
  const base = {
    sidebar: "flex min-h-11 items-center gap-3 rounded-md px-3 text-base font-medium",
    // Eight tabs share one row at 768 px: text only (no icons), tighter padding, and a label never wraps onto a second line.
    tabs: "flex min-h-11 min-w-11 items-center justify-center gap-2 whitespace-nowrap rounded-md px-2 text-base font-medium",
    bar: "flex min-h-14 flex-1 flex-col items-center justify-center gap-0.5 rounded-md text-sm font-medium",
    // Phone header: three text links must fit beside the brand at 320 px; spacing stays 8 px (V4) and each
    // target at least 44 px, so the width comes from the links' own padding.
    compact: "flex min-h-11 min-w-11 items-center justify-center rounded-md px-1 text-sm font-medium",
  }[layout];
  return (
    <ul aria-labelledby={labelledBy} className={layout === "sidebar" ? "flex flex-col gap-2" : layout === "compact" ? "flex gap-2" : "flex w-full gap-2"}>
      {links.map(({ href, label, Icon }) => {
        const active = isActive(pathname, href);
        const tone = active ? "bg-accent-soft text-accent-strong" : "text-ink-2 hover:bg-subtle hover:text-ink";
        return (
          <li key={href} className={layout === "bar" ? "flex flex-1" : undefined}>
            <Link href={href} prefetch={false} aria-current={active ? "page" : undefined} className={`${base} ${tone}`}>
              {layout === "compact" || layout === "tabs" ? null : <Icon />}
              <span>{label}</span>
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  // After a route change, keyboard focus starts at the new page's content instead of staying in the
  // navigation (on phones the tab bar is last in the document, so the next Tab would leave the page).
  const pathname = usePathname();
  const previous = useRef(pathname);
  useEffect(() => {
    if (previous.current === pathname) return;
    previous.current = pathname;
    const main = document.getElementById("main");
    // A page that already placed focus (for example the unlock token field) keeps it.
    if (!main || (main.contains(document.activeElement) && document.activeElement !== main)) return;
    main.focus({ preventScroll: true });
  }, [pathname]);
  return (
    <>
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded-md focus:bg-surface focus:px-4 focus:py-3 focus:shadow-md">
        Skip to content
      </a>
      <div className="lg:flex">
        <nav aria-label="Primary" className="sticky top-0 hidden h-dvh w-60 shrink-0 flex-col gap-6 border-r border-line bg-surface px-4 py-5 lg:flex">
          <Brand />
          <NavLinks layout="sidebar" links={PRIMARY_WIDE} />
          <div className="flex flex-col gap-2 border-t border-line pt-4">
            <p id="nav-manage" className="px-3 text-sm text-ink-3">Manage</p>
            <NavLinks layout="sidebar" links={SECONDARY} labelledBy="nav-manage" />
          </div>
          <p className="mt-auto px-3 text-sm text-ink-3">Private · local only</p>
        </nav>
        <div className="min-w-0 flex-1">
          <header className="sticky top-0 z-20 border-b border-line bg-surface lg:hidden">
            <div className="flex items-center justify-between gap-2 px-4 py-2 md:px-6">
              <Brand />
              <span className="hidden text-sm text-ink-3 md:inline">Private · local only</span>
              <nav aria-label="More" className="md:hidden">
                <NavLinks layout="compact" links={SECONDARY} />
              </nav>
            </div>
            <nav aria-label="Primary" className="hidden px-4 pb-2 md:block md:px-6">
              <NavLinks layout="tabs" links={[...PRIMARY_WIDE, ...SECONDARY]} />
            </nav>
          </header>
          <main id="main" tabIndex={-1} className="mx-auto w-full max-w-6xl px-4 pb-32 pt-5 outline-none md:px-6 md:pb-12 lg:px-8 lg:pt-8">
            {children}
          </main>
        </div>
      </div>
      {/* Persistent four-tab bar on phones: fixed on every route, clear of the home indicator. */}
      <nav aria-label="Primary" className="pb-safe fixed inset-x-0 bottom-0 z-20 border-t border-line bg-surface px-2 pt-1 shadow-md md:hidden">
        <NavLinks layout="bar" links={PRIMARY} />
      </nav>
    </>
  );
}
