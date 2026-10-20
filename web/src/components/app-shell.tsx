"use client";
// Responsive shell. One navigation is visible per breakpoint so tab order always matches the
// visual order: bottom bar after the content on phones, header tabs on tablets, a 240 px sidebar on desktop.
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, type ReactNode } from "react";
import { DataIcon, ImportIcon, LearningIcon, LibraryIcon } from "./icons";

const NAV = [
  { href: "/", label: "Library", Icon: LibraryIcon },
  { href: "/import", label: "Import", Icon: ImportIcon },
  { href: "/learning", label: "Learning", Icon: LearningIcon },
  { href: "/data-controls", label: "Data", Icon: DataIcon },
];

function isActive(pathname: string, href: string) {
  return href === "/" ? pathname === "/" || pathname.startsWith("/items/") : pathname.startsWith(href);
}

function Brand() {
  return (
    <Link href="/" prefetch={false} className="inline-flex min-h-11 items-center gap-2.5 rounded-md text-ink">
      <span aria-hidden="true" className="flex size-8 items-center justify-center rounded-full bg-accent font-serif text-base font-semibold text-on-accent">C</span>
      <span className="font-serif text-lg font-semibold">Chitragupta</span>
    </Link>
  );
}

function NavLinks({ layout }: { layout: "sidebar" | "tabs" | "bar" }) {
  const pathname = usePathname();
  const base = {
    sidebar: "flex min-h-11 items-center gap-3 rounded-md px-3 text-base font-medium",
    tabs: "flex min-h-11 items-center gap-2 rounded-md px-3 text-base font-medium",
    bar: "flex min-h-14 flex-1 flex-col items-center justify-center gap-0.5 rounded-md text-sm font-medium",
  }[layout];
  return (
    <ul className={layout === "sidebar" ? "flex flex-col gap-2" : "flex w-full gap-2"}>
      {NAV.map(({ href, label, Icon }) => {
        const active = isActive(pathname, href);
        const tone = active ? "bg-accent-soft text-accent-strong" : "text-ink-2 hover:bg-subtle hover:text-ink";
        return (
          <li key={href} className={layout === "bar" ? "flex flex-1" : undefined}>
            <Link href={href} prefetch={false} aria-current={active ? "page" : undefined} className={`${base} ${tone}`}>
              <Icon />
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
          <NavLinks layout="sidebar" />
          <p className="mt-auto px-3 text-sm text-ink-3">Private · local only</p>
        </nav>
        <div className="min-w-0 flex-1">
          <header className="sticky top-0 z-20 border-b border-line bg-surface lg:hidden">
            <div className="flex items-center justify-between gap-4 px-4 py-2 md:px-6">
              <Brand />
              <span className="text-sm text-ink-3">Private · local only</span>
            </div>
            <nav aria-label="Primary" className="hidden px-4 pb-2 md:block md:px-6">
              <NavLinks layout="tabs" />
            </nav>
          </header>
          <main id="main" tabIndex={-1} className="mx-auto w-full max-w-6xl px-4 pb-32 pt-5 outline-none md:px-6 md:pb-12 lg:px-8 lg:pt-8">
            {children}
          </main>
        </div>
      </div>
      {/* Persistent four-tab bar on phones: fixed on every route, clear of the home indicator. */}
      <nav aria-label="Primary" className="pb-safe fixed inset-x-0 bottom-0 z-20 border-t border-line bg-surface px-2 pt-1 shadow-md md:hidden">
        <NavLinks layout="bar" />
      </nav>
    </>
  );
}
