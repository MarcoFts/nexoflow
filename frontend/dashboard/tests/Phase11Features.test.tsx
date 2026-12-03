import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { ReactFlowProvider, type NodeProps } from "@xyflow/react";
import { describe, expect, it, vi } from "vitest";
import * as AuthContextModule from "@/app/AuthContext";
import { ExecutionsPage } from "@/features/executions/ExecutionsPage";
import { WorkflowNodeCard, type WorkflowFlowNode } from "@/features/workflows/WorkflowNodeCard";
import * as executionService from "@/services/executionService";
import * as workflowService from "@/services/workflowService";

function mockOperatorAuth() {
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
}

describe("Phase 11 Features", () => {
  it("muestra indicador SSE en vivo y duración en WorkflowNodeCard", () => {
    const nodeProps = {
      id: "n-1",
      type: "workflowNode",
      selected: false,
      zIndex: 1,
      isConnectable: true,
      positionAbsoluteX: 0,
      positionAbsoluteY: 0,
      dragging: false,
      draggable: true,
      selectable: true,
      deletable: true,
      data: {
        label: "Procesar IA",
        nodeType: "ai_processing",
        category: "ai",
        config: {},
        liveState: {
          node_id: "n-1",
          status: "completed",
          duration_ms: 142,
        },
      } as WorkflowFlowNode["data"],
    };

    render(
      <ReactFlowProvider>
        <WorkflowNodeCard {...(nodeProps as unknown as NodeProps<WorkflowFlowNode>)} />
      </ReactFlowProvider>,
    );

    expect(screen.getByTestId("live-node-badge-n-1")).toHaveTextContent("completed");
    expect(screen.getByTestId("live-node-badge-n-1")).toHaveTextContent("142 ms");
  });

  it("permite Time-Travel Replay desde nodo y navegar a Cron y DLQ en ExecutionsPage", async () => {
    mockOperatorAuth();

    vi.spyOn(executionService, "fetchExecutions").mockResolvedValue({
      executions: [
        {
          id: "exec-fail-1",
          workflow_id: "wf-1",
          workflow_name: "Cobranza",
          version_number: 1,
          status: "failed",
          execution_mode: "live",
          idempotency_key: "k-1",
          error_message: "Error remoto",
          duration_ms: 210,
          retry_count: 0,
          max_retries: 3,
          triggered_by_email: "op@acme.com",
          started_at: "2026-12-03T00:00:00Z",
          finished_at: "2026-12-03T00:00:01Z",
          created_at: "2026-12-03T00:00:00Z",
        },
      ],
    });

    vi.spyOn(executionService, "fetchExecutionDetail").mockResolvedValue({
      execution: {
        id: "exec-fail-1",
        workflow_id: "wf-1",
        workflow_name: "Cobranza",
        version_number: 1,
        status: "failed",
        execution_mode: "live",
        idempotency_key: "k-1",
        error_message: "Error remoto",
        duration_ms: 210,
        retry_count: 0,
        max_retries: 3,
        triggered_by_email: "op@acme.com",
        started_at: "2026-12-03T00:00:00Z",
        finished_at: "2026-12-03T00:00:01Z",
        created_at: "2026-12-03T00:00:00Z",
        trigger_payload: {},
        output_json: {},
        node_executions: [
          {
            id: "ne-http",
            node_id: "http1",
            node_type: "http_request",
            node_label: "API Externa",
            status: "failed",
            attempt_count: 1,
            input_json: {},
            output_json: {},
            error_message: "Timeout",
            started_at: "2026-12-03T00:00:00Z",
            finished_at: "2026-12-03T00:00:01Z",
            duration_ms: 190,
          },
        ],
      },
    });

    const replaySpy = vi.spyOn(executionService, "replayExecutionFromNode").mockResolvedValue({
      execution: {
        id: "exec-replay-2",
        workflow_id: "wf-1",
        workflow_name: "Cobranza",
        version_number: 1,
        status: "completed",
        execution_mode: "replay",
        resumed_from_node_id: "http1",
        idempotency_key: "replay:exec-fail-1:http1:abcd",
        error_message: "",
        duration_ms: 95,
        retry_count: 0,
        max_retries: 3,
        triggered_by_email: "op@acme.com",
        started_at: "2026-12-03T00:01:00Z",
        finished_at: "2026-12-03T00:01:00Z",
        created_at: "2026-12-03T00:01:00Z",
        trigger_payload: {},
        output_json: {},
        node_executions: [],
      },
    });

    vi.spyOn(workflowService, "fetchOrganizationSchedules").mockResolvedValue({
      schedules: [
        {
          id: "sched-1",
          workflow_id: "wf-1",
          workflow_name: "Cobranza",
          name: "Cierre Nocturno",
          cron_expression: "0 23 * * *",
          timezone_name: "America/Santiago",
          trigger_payload: {},
          is_active: true,
          next_run_at: "2026-12-04T02:00:00Z",
          last_run_at: null,
          last_execution_id: null,
          created_at: "2026-12-03T00:00:00Z",
          updated_at: "2026-12-03T00:00:00Z",
        },
      ],
    });

    vi.spyOn(executionService, "fetchDeadLetterEvents").mockResolvedValue({
      events: [
        {
          id: "dlq-1",
          source_type: "workflow_execution",
          workflow_id: "wf-1",
          workflow_name: "Cobranza",
          execution_id: "exec-fail-1",
          replayed_execution_id: null,
          payload_json: {},
          error_code: "RuntimeError",
          error_message: "Fallo recuperable DLQ",
          attempt_count: 1,
          status: "pending",
          resolved_by_email: null,
          resolved_at: null,
          created_at: "2026-12-03T00:00:01Z",
        },
      ],
    });

    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <ExecutionsPage />
      </QueryClientProvider>,
    );

    fireEvent.click(await screen.findByText("Cobranza"));
    fireEvent.click(await screen.findByText("Reanudar desde aquí"));
    fireEvent.click(screen.getByRole("button", { name: /Lanzar Replay/i }));

    await waitFor(() => {
      expect(replaySpy).toHaveBeenCalledWith("org-1", "exec-fail-1", "http1", undefined);
    });

    fireEvent.click(screen.getByRole("tab", { name: /Programaciones \(Cron\)/i }));
    expect(await screen.findByText(/Cierre Nocturno/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: /Dead-Letter Queue/i }));
    expect(await screen.findByText(/Fallo recuperable DLQ/i)).toBeInTheDocument();
  });
});
