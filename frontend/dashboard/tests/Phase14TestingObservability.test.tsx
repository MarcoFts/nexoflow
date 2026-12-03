import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { SystemStatusPage } from "@/features/system/SystemStatusPage";
import { WorkflowTestPanel } from "@/features/workflows/WorkflowTestPanel";

const mockCreateWorkflowTest = vi.fn().mockResolvedValue({
  test_case: {
    id: "tc-1",
    workflow_id: "wf-1",
    name: "Caso OK",
    description: "",
    trigger_payload_json: { amount: 1500 },
    node_mocks_json: {},
    assertions_json: [{ path: "status", operator: "eq", expected: "completed" }],
    is_active: true,
    created_at: "2026-12-03T12:00:00Z",
    updated_at: "2026-12-03T12:00:00Z",
  },
});

const mockRunWorkflowTests = vi.fn().mockResolvedValue({
  workflow_version_id: "ver-1",
  version_number: 1,
  all_passed: true,
  total: 1,
  passed_count: 1,
  failed_count: 0,
  runs: [
    {
      id: "run-1",
      workflow_id: "wf-1",
      workflow_version_id: "ver-1",
      version_number: 1,
      test_case_id: "tc-1",
      test_case_name: "Caso OK",
      passed: true,
      duration_ms: 4,
      final_status: "completed",
      assertions_results_json: [],
      node_outputs_json: {},
      error_message: "",
      created_at: "2026-12-03T12:00:00Z",
    },
  ],
});

vi.mock("@/services/workflowService", () => ({
  fetchWorkflowTests: vi.fn().mockResolvedValue({
    test_cases: [
      {
        id: "tc-1",
        workflow_id: "wf-1",
        name: "Caso OK",
        description: "",
        trigger_payload_json: { amount: 1500 },
        node_mocks_json: {},
        assertions_json: [{ path: "status", operator: "eq", expected: "completed" }],
        is_active: true,
        created_at: "2026-12-03T12:00:00Z",
        updated_at: "2026-12-03T12:00:00Z",
      },
    ],
  }),
  fetchWorkflowTestRuns: vi.fn().mockResolvedValue({ runs: [] }),
  createWorkflowTest: (...args: unknown[]) => mockCreateWorkflowTest(...args),
  deleteWorkflowTest: vi.fn(),
  runWorkflowTests: (...args: unknown[]) => mockRunWorkflowTests(...args),
  updateWorkflow: vi.fn().mockResolvedValue({ workflow: {} }),
}));

vi.mock("@/hooks/useSystemHealth", () => ({
  useSystemHealth: () => ({
    isLoading: false,
    isError: false,
    isFetching: false,
    refetch: vi.fn(),
    data: {
      status: "ok",
      version: "1.0.0",
      checks: { database: "ok", redis: "ok" },
      observability: {
        otel_enabled: true,
        metrics_endpoint: "/api/v1/metrics/",
      },
    },
  }),
}));

describe("Phase 14 Workflow Testing & Observability", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("permite crear casos declarativos y ejecutar la suite sandbox en WorkflowTestPanel", async () => {
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <WorkflowTestPanel
            orgId="org-1"
            workflow={{
              id: "wf-1",
              organization_id: "org-1",
              name: "WF Demo",
              slug: "wf-demo",
              description: "",
              status: "draft",
              current_version_number: 1,
              require_passing_tests_to_activate: false,
              created_at: "2026-12-03T12:00:00Z",
              updated_at: "2026-12-03T12:00:00Z",
            }}
            onClose={vi.fn()}
          />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    fireEvent.change(screen.getByLabelText("Nombre del caso"), {
      target: { value: "Caso nuevo" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Guardar caso" }));

    await waitFor(() => {
      expect(mockCreateWorkflowTest).toHaveBeenCalled();
    });

    const runSuiteBtn = await screen.findByRole("button", { name: "Ejecutar Suite" });
    fireEvent.click(runSuiteBtn);

    await waitFor(() => {
      expect(mockRunWorkflowTests).toHaveBeenCalledWith("org-1", "wf-1", {
        test_case_id: undefined,
      });
    });
    expect(await screen.findByText("Aprobado")).toBeInTheDocument();
  });

  it("renderiza tarjeta de observabilidad W3C traceparent y Prometheus en SystemStatusPage", () => {
    render(<SystemStatusPage />);
    expect(screen.getByText(/Observabilidad & Métricas Prometheus/i)).toBeInTheDocument();
    expect(screen.getByText("W3C traceparent activo")).toBeInTheDocument();
    expect(screen.getByText("/api/v1/metrics/")).toBeInTheDocument();
  });
});
