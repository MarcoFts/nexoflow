import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import * as AuthContextModule from "@/app/AuthContext";
import { DashboardPage } from "@/features/dashboard/DashboardPage";
import * as organizationService from "@/services/organizationService";

function renderDashboard() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, retryDelay: 0 } },
  });
  return render(
    <MemoryRouter>
      <QueryClientProvider client={client}>
        <DashboardPage />
      </QueryClientProvider>
    </MemoryRouter>,
  );
}

describe("DashboardPage", () => {
  it("renderiza métricas KPI, consumo y actividad reciente", async () => {
    vi.spyOn(AuthContextModule, "useAuth").mockReturnValue({
      status: "authenticated",
      user: {
        id: "u1",
        email: "owner@acme.com",
        full_name: "Owner",
        is_platform_admin: false,
        is_email_verified: true,
        created_at: "2026-12-02T00:00:00Z",
      },
      organizations: [{ organization_id: "org-1", name: "Acme Corp", slug: "acme", role: "owner" }],
      activeOrgId: "org-1",
      activeOrganization: {
        organization_id: "org-1",
        name: "Acme Corp",
        slug: "acme",
        role: "owner",
      },
      setActiveOrgId: vi.fn(),
      login: vi.fn(),
      logout: vi.fn(),
      refreshProfile: vi.fn(),
    });

    vi.spyOn(organizationService, "fetchDashboard").mockResolvedValue({
      organization: { id: "org-1", name: "Acme Corp", slug: "acme" },
      metrics: {
        total_workflows: 0,
        recent_executions: 0,
        successful_executions: 0,
        failed_executions: 0,
        pending_approvals: 0,
        avg_execution_ms: 0,
        active_members: 3,
        audit_events_30d: 4,
      },
      resource_usage: {
        plan: "Starter",
        executions_used: 0,
        executions_limit: 1000,
        active_members: 3,
        members_limit: 25,
      },
      audit_restricted: false,
      recent_activity: [
        {
          id: "ev-1",
          organization_id: "org-1",
          actor_id: "u1",
          actor_email: "owner@acme.com",
          action: "org.created",
          resource_type: "organization",
          resource_id: "org-1",
          correlation_id: "corr-1",
          metadata: {},
          created_at: "2026-12-02T12:00:00Z",
        },
      ],
    });

    renderDashboard();

    await waitFor(() => {
      expect(screen.getByText("Overview · Acme Corp")).toBeInTheDocument();
      expect(screen.getByText("Total de workflows")).toBeInTheDocument();
      expect(screen.getByText("Consumo de recursos")).toBeInTheDocument();
      expect(screen.getByText("org.created")).toBeInTheDocument();
    });
  });

  it("muestra estado de error con botón de reintento", async () => {
    vi.spyOn(AuthContextModule, "useAuth").mockReturnValue({
      status: "authenticated",
      user: null,
      organizations: [],
      activeOrgId: "org-1",
      activeOrganization: null,
      setActiveOrgId: vi.fn(),
      login: vi.fn(),
      logout: vi.fn(),
      refreshProfile: vi.fn(),
    });

    vi.spyOn(organizationService, "fetchDashboard").mockRejectedValue(new Error("Server error"));

    renderDashboard();

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/No se pudo cargar la información/i);
      expect(screen.getByRole("button", { name: /Reintentar/i })).toBeInTheDocument();
    });
  });
});
