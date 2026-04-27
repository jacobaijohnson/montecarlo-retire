import type { Metadata } from "next";
import { headers } from "next/headers";
import { Inter } from "next/font/google";
import "./globals.css";
import { Providers } from "@/components/layout/providers";

const inter = Inter({ subsets: ["latin"] });

export const metadata: Metadata = {
  title: "Monte Carlo Retire",
  description:
    "Comprehensive retirement planning with Monte Carlo simulations, tax optimization, and AI-powered advice.",
};

/**
 * Root layout — dynamically rendered on every request.
 *
 * Reading `headers()` opts the entire app out of static pre-rendering,
 * which is required for CSP nonce injection to work. Next.js reads the
 * `content-security-policy` request header (set by middleware.ts),
 * extracts the nonce, and automatically injects it into all framework
 * scripts, inline RSC payloads, and preload hints.
 *
 * The nonce is also available here for any custom `<Script>` tags that
 * need it (e.g. analytics or third-party scripts added in the future).
 *
 * Refs: Frontend review §Critical 3
 */
export default async function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  // Reading headers() forces dynamic rendering on every request,
  // which is required for per-request CSP nonce injection.
  const nonce = (await headers()).get("x-nonce") ?? undefined;

  return (
    <html lang="en" className="dark">
      <body className={inter.className}>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
