import type { Metadata } from "next";
import { Inter } from "next/font/google";
import "./globals.css";

import { getServerSession } from "@/lib/server-session";
import { AppShell } from "@/components/app-shell";

const inter = Inter({
  subsets: ["latin"],
  variable: "--font-inter",
  display: "swap",
});

export const metadata: Metadata = {
  title: "Vision OS - School Safety Platform",
  description:
    "Edge-local camera intelligence and safety operations platform under active development",
};

export default async function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  const session = await getServerSession();

  return (
    <html lang="en" className={inter.variable}>
      <body data-theme="light" className="min-h-screen bg-mist text-ink">
        {session ? (
          <AppShell session={session}>{children}</AppShell>
        ) : (
          <div className="flex min-h-screen flex-col justify-between">
            <main className="flex-1">{children}</main>
          </div>
        )}
      </body>
    </html>
  );
}
