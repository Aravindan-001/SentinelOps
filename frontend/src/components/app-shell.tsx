"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  AlertTriangle,
  LayoutDashboard,
  Menu,
  ShieldCheck,
  X,
} from "lucide-react";
import { useState } from "react";

const navigation = [
  { href: "/", label: "Overview", icon: LayoutDashboard },
  { href: "/events", label: "Events", icon: Activity },
  { href: "/incidents", label: "Incidents", icon: AlertTriangle },
];

function currentPageTitle(pathname: string): string {
  if (pathname.startsWith("/events")) return "Events";
  if (pathname.startsWith("/incidents")) return "Incidents";
  return "Overview";
}

function NavigationLinks({ onNavigate }: { onNavigate?: () => void }) {
  const pathname = usePathname() ?? "/";

  return (
    <nav aria-label="Primary navigation" className="space-y-1">
      {navigation.map(({ href, label, icon: Icon }) => {
        const active =
          pathname === href || (href !== "/" && pathname.startsWith(`${href}/`));

        return (
          <Link
            key={href}
            href={href}
            aria-current={active ? "page" : undefined}
            onClick={onNavigate}
            className={`group flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition-colors ${
              active
                ? "bg-[#c8f135]/10 text-[#d8f970]"
                : "text-slate-400 hover:bg-white/[0.04] hover:text-slate-100"
            }`}
          >
            <Icon
              aria-hidden="true"
              size={18}
              className={active ? "text-[#c8f135]" : "text-slate-500"}
            />
            {label}
            {active && (
              <span className="ml-auto h-1.5 w-1.5 rounded-full bg-[#c8f135]" />
            )}
          </Link>
        );
      })}
    </nav>
  );
}

function Brand() {
  return (
    <Link href="/" className="flex items-center gap-3" aria-label="SentinelOps home">
      <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#c8f135] text-[#0a0f1e]">
        <ShieldCheck aria-hidden="true" size={23} strokeWidth={2.2} />
      </span>
      <span>
        <span className="block text-sm font-semibold tracking-[0.12em] text-white">
          SENTINELOPS
        </span>
        <span className="mt-0.5 block text-[10px] uppercase tracking-[0.2em] text-slate-500">
          Security operations
        </span>
      </span>
    </Link>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname() ?? "/";
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  return (
    <div className="min-h-screen bg-[#0a0f1e] text-slate-100 lg:flex">
      <aside className="hidden w-64 shrink-0 border-r border-[#202a3d] bg-[#0d1423] px-5 py-6 lg:flex lg:flex-col">
        <Brand />
        <div className="mt-10">
          <p className="mb-3 px-3 text-[10px] font-semibold uppercase tracking-[0.2em] text-slate-600">
            Workspace
          </p>
          <NavigationLinks />
        </div>
        <div className="mt-auto rounded-xl border border-[#263249] bg-[#111a2b] p-4">
          <div className="flex items-center gap-2 text-xs font-medium text-slate-300">
            <span className="h-2 w-2 rounded-full bg-[#c8f135]" />
            Detection pipeline
          </div>
          <p className="mt-2 text-xs leading-5 text-slate-500">
            Events and incidents are served by the SentinelOps API.
          </p>
        </div>
      </aside>

      {mobileMenuOpen && (
        <>
          <button
            type="button"
            className="fixed inset-0 z-40 bg-black/60 lg:hidden"
            aria-label="Close navigation menu"
            onClick={() => setMobileMenuOpen(false)}
          />
          <aside className="fixed inset-y-0 left-0 z-50 w-[min(18rem,85vw)] border-r border-[#202a3d] bg-[#0d1423] px-5 py-6 shadow-2xl lg:hidden">
            <div className="flex items-center justify-between">
              <Brand />
              <button
                type="button"
                aria-label="Close navigation menu"
                className="rounded-lg p-2 text-slate-400 hover:bg-white/5 hover:text-white"
                onClick={() => setMobileMenuOpen(false)}
              >
                <X size={20} />
              </button>
            </div>
            <div className="mt-10">
              <p className="mb-3 px-3 text-[10px] font-semibold uppercase tracking-[0.2em] text-slate-600">
                Workspace
              </p>
              <NavigationLinks onNavigate={() => setMobileMenuOpen(false)} />
            </div>
          </aside>
        </>
      )}

      <div className="flex min-h-screen min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-[68px] items-center justify-between border-b border-[#202a3d] bg-[#0a0f1e]/95 px-4 backdrop-blur sm:px-7 lg:px-9">
          <div className="flex items-center gap-3">
            <button
              type="button"
              className="rounded-lg border border-[#29354a] p-2 text-slate-300 hover:bg-white/5 lg:hidden"
              aria-label="Open navigation menu"
              aria-expanded={mobileMenuOpen}
              onClick={() => setMobileMenuOpen(true)}
            >
              <Menu size={19} />
            </button>
            <div>
              <p className="text-sm font-semibold text-slate-100">
                {currentPageTitle(pathname)}
              </p>
              <p className="hidden text-[11px] text-slate-500 sm:block">
                Security operations workspace
              </p>
            </div>
          </div>
          <span className="rounded-full border border-[#29354a] px-3 py-1.5 text-[11px] font-medium text-slate-400">
            SENTINELOPS
          </span>
        </header>
        <main className="mx-auto w-full max-w-[1600px] flex-1 px-4 py-6 sm:px-7 sm:py-8 lg:px-9">
          {children}
        </main>
      </div>
    </div>
  );
}
