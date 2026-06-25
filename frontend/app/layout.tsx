import type { Metadata } from "next";
import { Inter } from "next/font/google";
import Link from "next/link";
import "./globals.css";
import { cn } from "../lib/utils";
import { Pickaxe, Search, LayoutDashboard } from "lucide-react";

const fontSans = Inter({ subsets: ["latin"], variable: "--font-sans" });

export const metadata: Metadata = {
  title: "Quarry Intelligence",
  description: "Global construction material site extraction",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body className={cn("min-h-screen font-sans antialiased bg-slate-50 text-slate-900", fontSans.variable)}>
        <header className="sticky top-0 z-50 w-full border-b border-slate-200 bg-white/80 backdrop-blur-md">
          <div className="container mx-auto flex h-15 items-center justify-between px-4 md:px-8">
            <Link href="/" className="flex items-center gap-2 font-bold text-slate-900 text-lg tracking-tight cursor-pointer">
              <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-indigo-600 text-white shadow-sm">
                <Pickaxe size={15} />
              </div>
              Quarry Intelligence
            </Link>
            <nav className="flex gap-1">
              <Link href="/" className="flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium text-slate-600 hover:bg-slate-100 hover:text-indigo-600 transition-colors cursor-pointer">
                <LayoutDashboard size={15} /> Dashboard
              </Link>
              <Link href="/sites" className="flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium text-slate-600 hover:bg-slate-100 hover:text-indigo-600 transition-colors cursor-pointer">
                <Search size={15} /> Global Search
              </Link>
            </nav>
          </div>
        </header>
        <main className="container mx-auto px-4 py-8 md:px-8">{children}</main>
      </body>
    </html>
  );
}