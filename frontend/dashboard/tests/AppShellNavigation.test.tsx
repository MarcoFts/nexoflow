import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import * as AuthContextModule from "@/app/AuthContext";
import { AppShell, OFFICIAL_NAV_ITEMS } from "@/layouts/AppShell";
import * as healthService from "@/services/healthService";

describe("AppShell", () => {
  it("renderiza los 10 módulos oficiales de navegación y permite cambiar organización", () => {
    const setActiveOrgId = vi.fn();
    vi.spyOn(healthService, "fetchSystemHealth").mockResolvedValue({
      status: "ok",
      version: "0.1.0-phase1",
      checks: { database: "ok", redis: "ok" },
    });

    vi.spyOn(AuthContextModule, "useAuth").mockReturnValue({
      status: "authenticated",
      user: {
        id: "u1",
        email: "dev@acme.com",
        full_name: "Dev User",
        is_platform_admin: false,
        is_email_verified: true,
        created_at: "2026-12-02T00:00:00Z",
      },
      organizations: [
        { organization_id: "org-1", name: "Acme", slug: "acme", role: "owner" },
        { organization_id: "org-2", name: "Beta", slug: "beta", role: "admin" },
      ],
      activeOrgId: "org-1",
      activeOrganization: {
        organization_id: "org-1",
        name: "Acme",
        slug: "acme",
        role: "owner",
      },
      setActiveOrgId,
      login: vi.fn(),
      logout: vi.fn(),
      refreshProfile: vi.fn(),
    });

    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <MemoryRouter>
          <AppShell>
            <div>Contenido</div>
          </AppShell>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    expect(OFFICIAL_NAV_ITEMS).toHaveLength(10);
    for (const item of OFFICIAL_NAV_ITEMS) {
      expect(screen.getByText(item.label)).toBeInTheDocument();
    }

    fireEvent.change(screen.getByLabelText(/Organización activa/i), {
      target: { value: "org-2" },
    });
    expect(setActiveOrgId).toHaveBeenCalledWith("org-2");
  });
});
