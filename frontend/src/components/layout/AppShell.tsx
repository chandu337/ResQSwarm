/** Responsive emergency command centre shell with sidebar and status bar. */

import { useState, type ReactNode } from "react";
import {
  Activity,
  Boxes,
  ClipboardList,
  Cpu,
  Eye,
  LayoutDashboard,
  LogIn,
  LogOut,
  Map as MapIcon,
  Menu,
  Radio,
  RefreshCw,
  Truck,
  UserCheck,
  Wifi,
  WifiOff,
  X,
} from "lucide-react";
import type { HealthResponse } from "../../types/api";

export type NavSectionId =
  | "command"
  | "map"
  | "requests"
  | "inventory"
  | "fleet"
  | "agents"
  | "deliveries";

interface NavItem {
  id: NavSectionId;
  label: string;
  icon: typeof LayoutDashboard;
}

export const NAV_ITEMS: NavItem[] = [
  { id: "command", label: "Command Centre", icon: LayoutDashboard },
  { id: "map", label: "Disaster Map", icon: MapIcon },
  { id: "requests", label: "Relief Requests", icon: ClipboardList },
  { id: "inventory", label: "Inventory & Suppliers", icon: Boxes },
  { id: "fleet", label: "Fleet Management", icon: Truck },
  { id: "agents", label: "AI Agent Activity", icon: Cpu },
  { id: "deliveries", label: "Delivery Tracking", icon: Activity },
];

interface AppShellProps {
  activeSection: NavSectionId;
  onNavigate: (section: NavSectionId) => void;
  health: HealthResponse | null;
  connected: boolean;
  isRefreshing: boolean;
  onRefresh: () => void;
  operatorEmail: string | null;
  onLogout: () => void;
  isReadOnlyDemo?: boolean;
  onExitDemo?: () => void;
  pendingRequestCount: number;
  children: ReactNode;
}

export function AppShell({
  activeSection,
  onNavigate,
  health,
  connected,
  isRefreshing,
  onRefresh,
  operatorEmail,
  onLogout,
  isReadOnlyDemo = false,
  onExitDemo,
  pendingRequestCount,
  children,
}: AppShellProps) {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const handleSelect = (id: NavSectionId) => {
    onNavigate(id);
    setMobileMenuOpen(false);
  };

  const navContent = (
    <nav aria-label="Emergency Operations Navigation" className="space-y-1 p-3">
      <p className="px-3 pb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
        Operations Modules
      </p>
      {NAV_ITEMS.map((item) => {
        const Icon = item.icon;
        const active = activeSection === item.id;
        return (
          <button
            key={item.id}
            type="button"
            onClick={() => handleSelect(item.id)}
            aria-current={active ? "page" : undefined}
            className={`flex w-full items-center justify-between rounded-lg px-3 py-2.5 text-left text-sm font-medium transition focus-visible:outline-2 focus-visible:outline-cyan-400 ${
              active
                ? "border border-cyan-500/40 bg-cyan-500/15 text-cyan-200"
                : "border border-transparent text-slate-300 hover:bg-slate-800/70 hover:text-white"
            }`}
          >
            <span className="flex items-center gap-2.5">
              <Icon
                className={`h-4 w-4 shrink-0 ${active ? "text-cyan-300" : "text-slate-400"}`}
                aria-hidden="true"
              />
              <span>{item.label}</span>
            </span>
            {item.id === "requests" && pendingRequestCount > 0 && (
              <span className="rounded-full bg-amber-500/20 px-2 py-0.5 text-[11px] font-semibold text-amber-300">
                {pendingRequestCount}
              </span>
            )}
          </button>
        );
      })}
    </nav>
  );

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:rounded-md focus:bg-cyan-400 focus:px-3 py-2 focus:text-sm focus:font-semibold focus:text-slate-950"
      >
        Skip to main content
      </a>

      <header className="sticky top-0 z-30 border-b border-slate-800 bg-slate-900/95 backdrop-blur">
        <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileMenuOpen((prev) => !prev)}
              aria-expanded={mobileMenuOpen}
              aria-controls="mobile-nav-drawer"
              aria-label={mobileMenuOpen ? "Close navigation menu" : "Open navigation menu"}
              className="rounded-lg border border-slate-700 bg-slate-800 p-2 text-slate-200 lg:hidden focus-visible:outline-2 focus-visible:outline-cyan-400"
            >
              {mobileMenuOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
            </button>

            <div
              className="flex h-10 w-10 items-center justify-center rounded-lg border border-cyan-500/40 bg-cyan-500/10 text-cyan-400"
              aria-hidden="true"
            >
              <Radio className="h-5 w-5" />
            </div>

            <div>
              <h1 className="text-base font-bold tracking-wider text-white sm:text-lg">
                RESQSWARM
              </h1>
              <p className="text-xs text-slate-300">
                Autonomous Emergency Response &amp; Supply Chain Logistics Swarm
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            {isReadOnlyDemo ? (
              <div
                data-testid="public-demo-guest-badge"
                className="flex items-center gap-1.5 rounded-lg border border-cyan-500/40 bg-cyan-950/50 px-2.5 py-1 text-xs text-cyan-200"
              >
                <Eye className="h-3.5 w-3.5 text-cyan-300" aria-hidden="true" />
                <span className="font-semibold">Public Demo Guest</span>
              </div>
            ) : (
              <div
                data-testid="authenticated-operator-email"
                className="flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-950/70 px-2.5 py-1 text-xs text-slate-200"
                title="Authenticated Firebase operator"
              >
                <UserCheck className="h-3.5 w-3.5 text-cyan-400" aria-hidden="true" />
                <span className="max-w-[190px] truncate font-medium">
                  {operatorEmail ?? "Authenticated Operator"}
                </span>
              </div>
            )}

            <span
              role="status"
              aria-live="polite"
              className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium ${
                connected
                  ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                  : "border-rose-500/40 bg-rose-500/10 text-rose-300"
              }`}
            >
              {connected ? (
                <Wifi className="h-3.5 w-3.5" aria-hidden="true" />
              ) : (
                <WifiOff className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              {connected ? "Backend Operational" : "Backend Unreachable"}
            </span>

            <span className="inline-flex items-center rounded-full border border-amber-500/40 bg-amber-500/10 px-2.5 py-1 text-xs font-semibold uppercase tracking-wide text-amber-300">
              {health?.app_mode === "production" ? "Production Mode" : "Demonstration Mode"}
            </span>

            <button
              type="button"
              onClick={onRefresh}
              disabled={isRefreshing}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-semibold text-slate-200 transition hover:bg-slate-700 focus-visible:outline-2 focus-visible:outline-cyan-400 disabled:opacity-60"
            >
              <RefreshCw
                className={`h-3.5 w-3.5 ${isRefreshing ? "animate-spin" : ""}`}
                aria-hidden="true"
              />
              <span>Refresh</span>
            </button>

            {isReadOnlyDemo ? (
              <button
                type="button"
                onClick={onExitDemo}
                className="inline-flex items-center gap-1.5 rounded-lg border border-cyan-500/40 bg-cyan-500/15 px-3 py-1.5 text-xs font-semibold text-cyan-200 transition hover:bg-cyan-500/25 focus-visible:outline-2 focus-visible:outline-cyan-400"
              >
                <LogIn className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Operator Sign In</span>
              </button>
            ) : (
              <button
                type="button"
                onClick={onLogout}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-semibold text-slate-200 transition hover:border-rose-500/50 hover:bg-rose-950/50 hover:text-rose-200 focus-visible:outline-2 focus-visible:outline-cyan-400"
              >
                <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Sign out</span>
              </button>
            )}
          </div>
        </div>

        {isReadOnlyDemo && (
          <div
            data-testid="public-demo-banner"
            role="status"
            className="border-t border-cyan-500/30 bg-cyan-950/60 px-4 py-2 text-xs text-cyan-100 sm:px-6"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p>
                <strong className="tracking-wide text-cyan-200">
                  PUBLIC DEMO — READ ONLY
                </strong>{" "}
                &middot; Viewing seeded Riverbend Valley emergency data. Operator
                mutations, stock reservations, and dispatches require Firebase sign-in.
              </p>
              {onExitDemo && (
                <button
                  type="button"
                  onClick={onExitDemo}
                  className="font-semibold text-cyan-300 underline hover:text-white focus-visible:outline-2 focus-visible:outline-cyan-400"
                >
                  Sign in as operator
                </button>
              )}
            </div>
          </div>
        )}

        {mobileMenuOpen && (
          <div
            id="mobile-nav-drawer"
            className="border-t border-slate-800 bg-slate-900 lg:hidden"
          >
            {navContent}
          </div>
        )}
      </header>

      <div className="flex flex-1">
        <aside className="hidden w-64 shrink-0 border-r border-slate-800 bg-slate-900/60 lg:block">
          {navContent}
          <div className="mx-3 mt-4 rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-[11px] leading-relaxed text-slate-400">
            <p className="font-semibold text-slate-200">Data Provenance Notice</p>
            <p className="mt-1">
              Seeded villages, depots, vehicles, and road hazards represent{" "}
              <span className="font-semibold text-slate-200">DEMONSTRATION DATA</span>.
              Simulated vehicle coordinates are not live GPS hardware telemetry.
            </p>
          </div>
        </aside>

        <main id="main-content" className="flex-1 overflow-x-hidden p-4 sm:p-6">
          <div className="mx-auto max-w-7xl space-y-6">{children}</div>
        </main>
      </div>
    </div>
  );
}
