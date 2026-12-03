import { useState, type ReactNode } from "react";
import {
  Activity,
  BarChart3,
  Bot,
  CreditCard,
  Database,
  GitBranch,
  LayoutDashboard,
  LogOut,
  Menu,
  Plug,
  Settings,
  Users,
  Workflow,
  X,
} from "lucide-react";
import { NavLink } from "react-router";
import { useAuth } from "@/app/AuthContext";
import { OrganizationSwitcher } from "@/components/OrganizationSwitcher";
import { StatusBadge } from "@/components/StatusBadge";
import { useSystemHealth } from "@/hooks/useSystemHealth";

export interface NavItem {
  label: string;
  to: string;
  icon: typeof LayoutDashboard;
}

export const OFFICIAL_NAV_ITEMS: NavItem[] = [
  { label: "Overview", to: "/", icon: LayoutDashboard },
  { label: "Workflows", to: "/workflows", icon: GitBranch },
  { label: "Executions", to: "/executions", icon: Activity },
  { label: "Integrations", to: "/integrations", icon: Plug },
  { label: "AI Intelligence", to: "/intelligence", icon: Bot },
  { label: "Data Engine", to: "/data-engine", icon: Database },
  { label: "Analytics", to: "/analytics", icon: BarChart3 },
  { label: "Team & Members", to: "/team", icon: Users },
  { label: "Settings", to: "/settings", icon: Settings },
  { label: "Billing", to: "/billing", icon: CreditCard },
];

/**
 * Shell principal SaaS con barra lateral de 10 módulos, barra superior y soporte responsive.
 */
export function AppShell({
  children,
  onCreateOrganization,
}: {
  children: ReactNode;
  onCreateOrganization?: () => void;
}) {
  const { user, logout } = useAuth();
  const { data: health, isError: healthError } = useSystemHealth();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const healthStatus = healthError ? "error" : (health?.status ?? "loading");

  return (
    <div className="flex min-h-screen bg-slate-950 text-slate-100">
      {/* Sidebar Desktop */}
      <aside className="hidden w-64 shrink-0 flex-col border-r border-slate-800/80 bg-slate-900/50 lg:flex">
        <div className="flex items-center gap-3 border-b border-slate-800/80 px-5 py-4">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-500/15 text-indigo-400 ring-1 ring-indigo-500/30">
            <Workflow className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <p className="text-sm font-semibold tracking-tight text-white">NexoFlow</p>
            <p className="text-[11px] text-slate-400">Connect. Automate. Evolve.</p>
          </div>
        </div>

        <nav aria-label="Navegación principal" className="flex-1 space-y-1 p-3">
          {OFFICIAL_NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.to === "/"}
                className={({ isActive }) =>
                  `flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition ${
                    isActive
                      ? "bg-indigo-500/15 text-indigo-300 ring-1 ring-indigo-500/30"
                      : "text-slate-400 hover:bg-slate-800/60 hover:text-slate-100"
                  }`
                }
              >
                <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span>{item.label}</span>
              </NavLink>
            );
          })}
        </nav>

        <div className="border-t border-slate-800/80 p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Plataforma</span>
            <StatusBadge status={healthStatus} />
          </div>
        </div>
      </aside>

      {/* Drawer móvil */}
      {mobileMenuOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <div
            className="fixed inset-0 bg-slate-950/80 backdrop-blur-xs"
            onClick={() => setMobileMenuOpen(false)}
          />
          <aside className="relative z-50 flex w-64 flex-col border-r border-slate-800 bg-slate-900">
            <div className="flex items-center justify-between border-b border-slate-800 px-4 py-4">
              <span className="text-sm font-semibold text-white">NexoFlow</span>
              <button
                type="button"
                aria-label="Cerrar menú"
                onClick={() => setMobileMenuOpen(false)}
                className="rounded-md p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <nav aria-label="Navegación móvil" className="flex-1 space-y-1 p-3">
              {OFFICIAL_NAV_ITEMS.map((item) => {
                const Icon = item.icon;
                return (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    end={item.to === "/"}
                    onClick={() => setMobileMenuOpen(false)}
                    className={({ isActive }) =>
                      `flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition ${
                        isActive
                          ? "bg-indigo-500/15 text-indigo-300"
                          : "text-slate-400 hover:bg-slate-800/60 hover:text-slate-100"
                      }`
                    }
                  >
                    <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                    <span>{item.label}</span>
                  </NavLink>
                );
              })}
            </nav>
          </aside>
        </div>
      )}

      {/* Área principal */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 border-b border-slate-800/80 bg-slate-950/85 backdrop-blur">
          <div className="flex items-center justify-between gap-4 px-4 py-3 sm:px-6">
            <div className="flex items-center gap-3">
              <button
                type="button"
                aria-label="Abrir menú de navegación"
                onClick={() => setMobileMenuOpen(true)}
                className="rounded-lg border border-slate-800 p-2 text-slate-300 hover:bg-slate-900 lg:hidden"
              >
                <Menu className="h-4 w-4" />
              </button>
              <OrganizationSwitcher onCreateClick={onCreateOrganization} />
            </div>

            <div className="flex items-center gap-3">
              {user && (
                <div className="hidden text-right sm:block">
                  <p className="text-xs font-medium text-slate-200">{user.full_name}</p>
                  <p className="text-[11px] text-slate-400">{user.email}</p>
                </div>
              )}
              <button
                type="button"
                onClick={() => void logout()}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-300 transition hover:border-slate-700 hover:bg-slate-800 hover:text-white"
              >
                <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Salir</span>
              </button>
            </div>
          </div>
        </header>

        <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:px-6">{children}</main>
      </div>
    </div>
  );
}
