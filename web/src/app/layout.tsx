import type { Metadata, Viewport } from "next";
import { connection } from "next/server";
import type { ReactNode } from "react";
import { AppShell } from "@/components/app-shell";
import { ApiProvider } from "@/lib/api/provider";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "Chitragupta", template: "%s · Chitragupta" },
  description: "Private personal library",
  robots: { index: false, follow: false },
  referrer: "no-referrer",
};

export const viewport: Viewport = { width: "device-width", initialScale: 1 };

export default async function RootLayout({ children }: { children: ReactNode }) {
  // Render per request so the CSP nonce from src/proxy.ts reaches every framework script. The shell
  // contains no private data; private reads happen only in the browser.
  await connection();
  return (
    <html lang="en">
      <body>
        <ApiProvider>
          <AppShell>{children}</AppShell>
        </ApiProvider>
      </body>
    </html>
  );
}
