import { useEffect, useState, type ReactNode } from "react";
import {
  Activity,
  BarChart3,
  Bot,
  Command,
  CreditCard,
  Database,
  GitBranch,
  LayoutDashboard,
  LogOut,
  Menu,
  Plug,
  Search,
  Settings,
  Users,
  X,
} from "lucide-react";
import { NavLink, useNavigate } from "react-router";
import { useAuth } from "@/app/AuthContext";
import { BrandMark } from "@/components/BrandMark";
import { OrganizationSwitcher } from "@/components/OrganizationSwitcher";
import { StatusBadge } from "@/components/StatusBadge";
import { useSystemHealth } from "@/hooks/useSystemHealth";

export interface NavItem {
  label: string;
  to: string;
  icon: typeof LayoutDashboard;
  group: "Operaciones" | "Motor & IA" | "Organización";
}

export const OFFICIAL_NAV_ITEMS: NavItem[] = [
  { label: "Overview", to: "/", icon: LayoutDashboard, group: "Operaciones" },
  { label: "Workflows", to: "/workflows", icon: GitBranch, group: "Operaciones" },
  { label: "Executions", to: "/executions", icon: Activity, group: "Operaciones" },
  { label: "Integrations", to: "/integrations", icon: Plug, group: "Motor & IA" },
  { label: "AI Intelligence", to: "/intelligence", icon: Bot, group: "Motor & IA" },
  { label: "Data Engine", to: "/data-engine", icon: Database, group: "Motor & IA" },
  { label: "Analytics", to: "/analytics", icon: BarChart3, group: "Motor & IA" },
  { label: "Team & Members", to: "/team", icon: Users, group: "Organización" },
  { label: "Settings", to: "/settings", icon: Settings, group: "Organización" },
  { label: "Billing", to: "/billing", icon: CreditCard, group: "Organización" },
];

const NAV_GROUPS: NavItem["group"][] = ["Operaciones", "Motor & IA", "Organización"];

/**
 * Shell principal SaaS con barra lateral agrupada, Command Palette (Ctrl+K) y soporte responsive.
 */
export function AppShell({
  children,
  onCreateOrganization,
}: {
  children: ReactNode;
  onCreateOrganization?: () => void;
}) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const { data: health, isError: healthError } = useSystemHealth();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [commandOpen, setCommandOpen] = useState(false);
  const [commandQuery, setCommandQuery] = useState("");

  const healthStatus = healthError ? "error" : (health?.status ?? "loading");

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setCommandOpen((prev) => !prev);
      } else if (event.key === "Escape") {
        setCommandOpen(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const filteredCommands = OFFICIAL_NAV_ITEMS.filter((item) =>
    item.label.toLowerCase().includes(commandQuery.trim().toLowerCase()),
  );

  const renderNavGroups = (onItemClick?: () => void) =>
    NAV_GROUPS.map((group) => (
      <div key={group} className="space-y-1">
        <p className="px-2.5 pt-3 pb-1 text-[10px] font-semibold uppercase tracking-[0.08em] text-zinc-500">
          {group}
        </p>
        {OFFICIAL_NAV_ITEMS.filter((item) => item.group === group).map((item) => {
          const Icon = item.icon;
          return (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === "/"}
              onClick={onItemClick}
              className={({ isActive }) =>
                `relative flex items-center gap-2.5 rounded-md px-2.5 py-1.5 text-[13px] font-medium transition ${
                  isActive
                    ? "bg-white/[0.07] text-white"
                    : "text-zinc-400 hover:bg-white/[0.04] hover:text-zinc-100"
                }`
              }
            >
              {({ isActive }) => (
                <>
                  {isActive && (
                    <span
                      aria-hidden="true"
                      className="absolute left-0 top-1.5 bottom-1.5 w-0.5 rounded-full bg-orange-500"
                    />
                  )}
                  <Icon
                    className={`h-4 w-4 shrink-0 ${isActive ? "text-orange-400" : ""}`}
                    aria-hidden="true"
                  />
                  <span>{item.label}</span>
                </>
              )}
            </NavLink>
          );
        })}
      </div>
    ));

  return (
    <div className="flex min-h-screen bg-[#0B0B0D] text-zinc-100">
      {/* Sidebar Desktop */}
      <aside className="hidden w-60 shrink-0 flex-col border-r border-white/[0.07] bg-[#101013] lg:flex">
        <div className="flex items-center gap-2.5 border-b border-white/[0.07] px-4 py-3.5">
          <BrandMark className="h-8 w-8 shrink-0" />
          <div>
            <p className="font-display text-sm font-semibold tracking-tight text-white">NexoFlow</p>
            <p className="font-mono text-[10px] text-zinc-500">v2.0 · enterprise</p>
          </div>
        </div>

        <nav aria-label="Navegación principal" className="flex-1 overflow-y-auto px-2.5 py-2">
          {renderNavGroups()}
        </nav>

        <div className="border-t border-white/[0.07] px-4 py-3">
          <div className="flex items-center justify-between text-xs text-zinc-400">
            <span className="font-mono text-[11px]">Infraestructura</span>
            <StatusBadge status={healthStatus} />
          </div>
        </div>
      </aside>

      {/* Drawer móvil */}
      {mobileMenuOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <div
            className="fixed inset-0 bg-black/80 backdrop-blur-xs"
            onClick={() => setMobileMenuOpen(false)}
          />
          <aside className="relative z-50 flex w-60 flex-col border-r border-white/10 bg-[#101013]">
            <div className="flex items-center justify-between border-b border-white/[0.07] px-4 py-3.5">
              <div className="flex items-center gap-2">
                <BrandMark className="h-7 w-7" />
                <span className="font-display text-sm font-semibold text-white">NexoFlow</span>
              </div>
              <button
                type="button"
                aria-label="Cerrar menú"
                onClick={() => setMobileMenuOpen(false)}
                className="rounded-md p-1 text-zinc-400 hover:bg-white/[0.06] hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <nav aria-label="Navegación móvil" className="flex-1 overflow-y-auto px-2.5 py-2">
              {renderNavGroups(() => setMobileMenuOpen(false))}
            </nav>
          </aside>
        </div>
      )}

      {/* Command Palette (Ctrl+K) */}
      {commandOpen && (
        <div
          className="fixed inset-0 z-50 flex items-start justify-center bg-black/75 px-4 pt-24 backdrop-blur-xs"
          onClick={() => setCommandOpen(false)}
        >
          <div
            role="dialog"
            aria-label="Navegación rápida"
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-lg overflow-hidden rounded-lg border border-white/15 bg-[#121215] shadow-2xl"
          >
            <div className="flex items-center gap-2.5 border-b border-white/[0.07] px-3.5 py-3">
              <Search className="h-4 w-4 text-zinc-500" aria-hidden="true" />
              <input
                autoFocus
                type="text"
                placeholder="Ir a módulo (Workflows, Executions, AI, Billing...)"
                value={commandQuery}
                onChange={(e) => setCommandQuery(e.target.value)}
                className="w-full bg-transparent text-sm text-zinc-100 placeholder:text-zinc-500 focus:outline-none"
              />
              <kbd className="rounded border border-white/10 bg-[#18181C] px-1.5 py-0.5 font-mono text-[10px] text-zinc-400">
                ESC
              </kbd>
            </div>
            <ul className="max-h-72 overflow-y-auto p-1.5">
              {filteredCommands.map((item) => {
                const Icon = item.icon;
                return (
                  <li key={item.to}>
                    <button
                      type="button"
                      onClick={() => {
                        navigate(item.to);
                        setCommandOpen(false);
                        setCommandQuery("");
                      }}
                      className="flex w-full items-center justify-between rounded-md px-3 py-2 text-left text-xs text-zinc-200 transition hover:bg-white/[0.06]"
                    >
                      <span className="flex items-center gap-2.5">
                        <Icon className="h-4 w-4 text-orange-400" aria-hidden="true" />
                        {item.label}
                      </span>
                      <span className="font-mono text-[10px] text-zinc-500">{item.group}</span>
                    </button>
                  </li>
                );
              })}
              {filteredCommands.length === 0 && (
                <li className="px-3 py-4 text-center text-xs text-zinc-500">
                  Sin módulos coincidentes.
                </li>
              )}
            </ul>
          </div>
        </div>
      )}

      {/* Área principal */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 border-b border-white/[0.07] bg-[#0B0B0D]/90 backdrop-blur">
          <div className="flex items-center justify-between gap-4 px-4 py-2.5 sm:px-6">
            <div className="flex items-center gap-3">
              <button
                type="button"
                aria-label="Abrir menú de navegación"
                onClick={() => setMobileMenuOpen(true)}
                className="rounded-md border border-white/10 p-1.5 text-zinc-300 hover:bg-[#18181C] lg:hidden"
              >
                <Menu className="h-4 w-4" />
              </button>
              <OrganizationSwitcher onCreateClick={onCreateOrganization} />
              <button
                type="button"
                onClick={() => setCommandOpen(true)}
                className="hidden items-center gap-2 rounded-md border border-white/10 bg-[#121215] px-2.5 py-1.5 text-xs text-zinc-400 transition hover:border-white/20 hover:text-zinc-200 md:inline-flex"
              >
                <Command className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Ir a módulo...</span>
                <kbd className="rounded border border-white/10 bg-[#18181C] px-1.5 py-0.5 font-mono text-[10px] text-zinc-500">
                  Ctrl+K
                </kbd>
              </button>
            </div>

            <div className="flex items-center gap-3">
              {user && (
                <div className="hidden text-right sm:block">
                  <p className="text-xs font-medium text-zinc-200">{user.full_name}</p>
                  <p className="font-mono text-[11px] text-zinc-500">{user.email}</p>
                </div>
              )}
              <button
                type="button"
                onClick={() => void logout()}
                className="inline-flex items-center gap-1.5 rounded-md border border-white/10 bg-[#18181C] px-3 py-1.5 text-xs font-medium text-zinc-300 transition hover:border-white/20 hover:bg-[#202026] hover:text-white"
              >
                <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Salir</span>
              </button>
            </div>
          </div>
        </header>

        <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-7 sm:px-6">{children}</main>
      </div>
    </div>
  );
}
