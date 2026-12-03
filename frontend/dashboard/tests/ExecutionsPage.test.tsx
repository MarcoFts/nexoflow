import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import * as AuthContextModule from "@/app/AuthContext";
import { ExecutionsPage } from "@/features/executions/ExecutionsPage";
import * as executionService from "@/services/executionService";

describe("ExecutionsPage", () => {
  it("lista ejecuciones, muestra detalle por nodo y permite reintentar fallidas", async () => {
    vi.spyOn(AuthContextModule, "useAuth").mockReturnValue({
      status: "authenticated",
      user: {
        id: "u1",
        email: "op@acme.com",
        full_name: "Operator",
        is_platform_admin: false,
        is_email_verified: true,
        created_at: "2026-12-02T00:00:00Z",
      },
      organizations: [{ organization_id: "org-1", name: "Acme", slug: "acme", role: "operator" }],
      activeOrgId: "org-1",
      activeOrganization: {
        organization_id: "org-1",
        name: "Acme",
        slug: "acme",
        role: "operator",
      },
      setActiveOrgId: vi.fn(),
      login: vi.fn(),
      logout: vi.fn(),
      refreshProfile: vi.fn(),
    });

    vi.spyOn(executionService, "fetchExecutions").mockResolvedValue({
      executions: [
        {
          id: "exec-1",
          workflow_id: "wf-1",
          workflow_name: "Facturación",
          version_number: 2,
          status: "failed",
          idempotency_key: "key-1",
          error_message: "Timeout externo",
          duration_ms: 420,
          retry_count: 0,
          max_retries: 3,
          triggered_by_email: "op@acme.com",
          started_at: "2026-12-02T12:00:00Z",
          finished_at: "2026-12-02T12:00:01Z",
          created_at: "2026-12-02T12:00:00Z",
        },
      ],
    });

    vi.spyOn(executionService, "fetchExecutionDetail").mockResolvedValue({
      execution: {
        id: "exec-1",
        workflow_id: "wf-1",
        workflow_name: "Facturación",
        version_number: 2,
        status: "failed",
        idempotency_key: "key-1",
        error_message: "Timeout externo",
        duration_ms: 420,
        retry_count: 0,
        max_retries: 3,
        triggered_by_email: "op@acme.com",
        started_at: "2026-12-02T12:00:00Z",
        finished_at: "2026-12-02T12:00:01Z",
        created_at: "2026-12-02T12:00:00Z",
        trigger_payload: {},
        output_json: {},
        node_executions: [
          {
            id: "ne-1",
            node_id: "t1",
            node_type: "trigger",
            node_label: "Inicio",
            status: "completed",
            attempt_count: 1,
            input_json: {},
            output_json: { payload: {} },
            error_message: "",
            started_at: "2026-12-02T12:00:00Z",
            finished_at: "2026-12-02T12:00:00Z",
            duration_ms: 5,
          },
        ],
      },
    });

    const retrySpy = vi.spyOn(executionService, "retryExecution").mockResolvedValue({
      execution: {
        id: "exec-1",
        workflow_id: "wf-1",
        workflow_name: "Facturación",
        version_number: 2,
        status: "completed",
        idempotency_key: "key-1",
        error_message: "",
        duration_ms: 450,
        retry_count: 1,
        max_retries: 3,
        triggered_by_email: "op@acme.com",
        started_at: "2026-12-02T12:00:00Z",
        finished_at: "2026-12-02T12:00:01Z",
        created_at: "2026-12-02T12:00:00Z",
        trigger_payload: {},
        output_json: {},
        node_executions: [],
      },
    });

    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <ExecutionsPage />
      </QueryClientProvider>,
    );

    expect(await screen.findByText("Facturación")).toBeInTheDocument();
    fireEvent.click(screen.getByText("Facturación"));

    expect(await screen.findByText(/Inicio \(trigger\)/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Reintentar/i }));

    await waitFor(() => {
      expect(retrySpy).toHaveBeenCalledWith("org-1", "exec-1");
    });
  });
});
