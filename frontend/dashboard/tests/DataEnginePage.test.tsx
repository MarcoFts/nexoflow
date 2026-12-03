import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import * as AuthContextModule from "@/app/AuthContext";
import { DataEnginePage } from "@/features/data-engine/DataEnginePage";
import * as dataEngineService from "@/services/dataEngineService";

describe("DataEnginePage", () => {
  it("permite aprobar solicitudes pendientes y ejecutar pipelines de datos", async () => {
    vi.spyOn(AuthContextModule, "useAuth").mockReturnValue({
      status: "authenticated",
      user: {
        id: "u1",
        email: "admin@acme.com",
        full_name: "Admin",
        is_platform_admin: false,
        is_email_verified: true,
        created_at: "2026-12-03T00:00:00Z",
      },
      organizations: [{ organization_id: "org-1", name: "Acme", slug: "acme", role: "admin" }],
      activeOrgId: "org-1",
      activeOrganization: {
        organization_id: "org-1",
        name: "Acme",
        slug: "acme",
        role: "admin",
      },
      setActiveOrgId: vi.fn(),
      login: vi.fn(),
      logout: vi.fn(),
      refreshProfile: vi.fn(),
    });

    vi.spyOn(dataEngineService, "fetchApprovals").mockResolvedValue({
      approvals: [
        {
          id: "app-1",
          execution_id: "exec-99",
          execution_status: "waiting_approval",
          workflow_name: "Compra Mayor",
          node_id: "ap1",
          required_role: "admin",
          instructions: "Validar orden.",
          status: "pending",
          expires_at: "2026-12-05T00:00:00Z",
          decided_by_email: null,
          decided_at: null,
          decision_comment: "",
          created_at: "2026-12-03T00:00:00Z",
        },
      ],
    });

    vi.spyOn(dataEngineService, "fetchNotifications").mockResolvedValue({
      notifications: [
        {
          id: "n-1",
          category: "approval",
          title: "Aprobación requerida: Compra Mayor",
          message: "Esperando revisión.",
          resource_type: "approval",
          resource_id: "app-1",
          is_read: false,
          read_at: null,
          created_at: "2026-12-03T00:00:00Z",
        },
      ],
    });

    vi.spyOn(dataEngineService, "fetchDataPipelines").mockResolvedValue({
      pipelines: [
        {
          id: "pl-1",
          name: "Limpieza Clientes",
          slug: "limpieza-clientes",
          description: "",
          rules_json: [{ field: "email", operation: "normalize_email" }],
          quality_checks_json: [{ field: "email", check: "required" }],
          is_active: true,
          created_at: "2026-12-03T00:00:00Z",
          updated_at: "2026-12-03T00:00:00Z",
        },
      ],
    });

    const decideSpy = vi.spyOn(dataEngineService, "decideApproval").mockResolvedValue({
      approval: {
        id: "app-1",
        execution_id: "exec-99",
        execution_status: "completed",
        workflow_name: "Compra Mayor",
        node_id: "ap1",
        required_role: "admin",
        instructions: "Validar orden.",
        status: "approved",
        expires_at: "2026-12-05T00:00:00Z",
        decided_by_email: "admin@acme.com",
        decided_at: "2026-12-03T00:10:00Z",
        decision_comment: "",
        created_at: "2026-12-03T00:00:00Z",
      },
    });

    const runSpy = vi.spyOn(dataEngineService, "runDataPipeline").mockResolvedValue({
      run_id: "run-1",
      records_in: 2,
      records_valid: 1,
      records_invalid: 1,
      quality_score: "50.00",
      normalized_records: [{ email: "cliente@acme.com", amount: "150" }],
      issues: [],
    });

    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={queryClient}>
        <DataEnginePage />
      </QueryClientProvider>,
    );

    await waitFor(() => {
      expect(screen.getAllByText(/Compra Mayor/).length).toBeGreaterThanOrEqual(2);
      expect(screen.getByText("Limpieza Clientes")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Aprobar y reanudar/i }));
    await waitFor(() => {
      expect(decideSpy).toHaveBeenCalledWith("org-1", "app-1", {
        decision: "approved",
        comment: "",
      });
    });

    fireEvent.click(screen.getByRole("button", { name: /Ejecutar lote de prueba/i }));
    await waitFor(() => {
      expect(runSpy).toHaveBeenCalled();
      expect(screen.getByText(/Lote procesado\. Calidad: 50\.00%/)).toBeInTheDocument();
    });
  });
});
