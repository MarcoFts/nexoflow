import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import * as AuthContextModule from "@/app/AuthContext";
import { ExecutionsPage } from "@/features/executions/ExecutionsPage";
import { FlowCopilotPanel } from "@/features/workflows/FlowCopilotPanel";
import * as executionService from "@/services/executionService";
import * as intelligenceService from "@/services/intelligenceService";
import * as workflowService from "@/services/workflowService";

describe("Fase 15: AI Flow Copilot y AI Debugger", () => {
  it("genera un DAG validado desde lenguaje natural, aplica al canvas y crea tests sugeridos", async () => {
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    const generateSpy = vi
      .spyOn(intelligenceService, "generateWorkflowWithCopilot")
      .mockResolvedValue({
        workflow_draft: {
          name: "Copilot: Factura con aprobación",
          description: "Flujo generado",
          rationale: "Se diseñó un DAG con 4 nodos y bifurcación.",
          definition: {
            variables: [],
            nodes: [
              {
                id: "trigger_1",
                type: "trigger",
                label: "Webhook",
                position: { x: 80, y: 180 },
                config: { trigger_mode: "webhook" },
              },
              {
                id: "end_1",
                type: "end",
                label: "Fin",
                position: { x: 340, y: 180 },
                config: { final_status: "completed" },
              },
            ],
            edges: [{ id: "e1", source: "trigger_1", target: "end_1" }],
          },
          suggested_test_cases: [
            {
              name: "Camino feliz estándar",
              description: "Prueba básica",
              input_payload: { amount: 1000 },
              mock_responses: {},
              assertions: [{ path: "status", operator: "eq", expected: "completed" }],
            },
          ],
        },
        validation: {
          is_valid: true,
          errors: [],
          warnings: [],
          topological_order: ["trigger_1", "end_1"],
        },
        usage: {
          input_tokens: 40,
          output_tokens: 80,
          total_tokens: 120,
          estimated_cost_usd: "0.000100",
          model_name: "nexoflow-structured-v1",
          provider_type: "local_deterministic",
          latency_ms: 12,
        },
      });

    const createTestSpy = vi.spyOn(workflowService, "createWorkflowTest").mockResolvedValue({
      test_case: {
        id: "tc-gen-1",
        workflow_id: "wf-1",
        name: "Camino feliz estándar",
        description: "Prueba básica",
        trigger_payload_json: { amount: 1000 },
        node_mocks_json: {},
        assertions_json: [{ path: "status", operator: "eq", expected: "completed" }],
        is_active: true,
        created_at: "2026-12-03T12:00:00Z",
        updated_at: "2026-12-03T12:00:00Z",
      },
    });

    const onApply = vi.fn();

    render(
      <QueryClientProvider client={queryClient}>
        <FlowCopilotPanel
          orgId="org-1"
          workflowId="wf-1"
          onApplyDefinition={onApply}
          onClose={vi.fn()}
        />
      </QueryClientProvider>,
    );

    const textarea = screen.getByLabelText("Describe el workflow que deseas construir");
    fireEvent.change(textarea, {
      target: {
        value: "Recibe webhook de factura y notifica por correo si supera el umbral",
      },
    });
    fireEvent.click(screen.getByRole("button", { name: /Generar flujo con IA/i }));

    await waitFor(() => {
      expect(generateSpy).toHaveBeenCalledTimes(1);
    });
    expect(screen.getByText(/Grafo DAG válido/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Aplicar al canvas/i }));
    expect(onApply).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole("button", { name: /Crear tests sugeridos/i }));
    await waitFor(() => {
      expect(createTestSpy).toHaveBeenCalledTimes(1);
    });
  });

  it("diagnostica una ejecución fallida con PII Vault y carga el fix en Time-Travel Replay", async () => {
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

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
          id: "exec-fail-1",
          workflow_id: "wf-1",
          workflow_name: "Cobranza",
          version_number: 1,
          status: "failed",
          idempotency_key: "key-fail-1",
          error_message: "Error de validación: falta email",
          duration_ms: 120,
          retry_count: 0,
          max_retries: 3,
          triggered_by_email: "op@acme.com",
          started_at: "2026-12-03T12:00:00Z",
          finished_at: "2026-12-03T12:00:01Z",
          created_at: "2026-12-03T12:00:00Z",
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
        idempotency_key: "key-fail-1",
        error_message: "Error de validación: falta email",
        duration_ms: 120,
        retry_count: 0,
        max_retries: 3,
        triggered_by_email: "op@acme.com",
        started_at: "2026-12-03T12:00:00Z",
        finished_at: "2026-12-03T12:00:01Z",
        created_at: "2026-12-03T12:00:00Z",
        trigger_payload: {},
        output_json: {},
        node_executions: [
          {
            id: "ne-1",
            node_id: "email_1",
            node_type: "send_email",
            node_label: "Enviar aviso",
            status: "failed",
            attempt_count: 1,
            input_json: {},
            output_json: {},
            error_message: "Falta destinatario",
            duration_ms: 30,
            started_at: "2026-12-03T12:00:00Z",
            finished_at: "2026-12-03T12:00:00Z",
          },
        ],
      },
    });

    const diagnoseSpy = vi.spyOn(intelligenceService, "diagnoseExecutionWithAI").mockResolvedValue({
      source: "execution",
      target_id: "exec-fail-1",
      pii_protection_mode: "vault_reversible",
      diagnosis: {
        root_cause: "Error de validación o datos incompletos en el contexto",
        category: "validation_data",
        severity: "medium",
        explanation: "Falta el campo email en el contexto de entrada.",
        recommended_actions: ["Cargar el JSON corregido en Replay."],
        suggested_override_context: { email: "ops@example.com" },
        suggested_replay_node_id: "email_1",
        confidence: 0.89,
      },
      usage: {
        input_tokens: 50,
        output_tokens: 60,
        total_tokens: 110,
        estimated_cost_usd: "0.000100",
        model_name: "nexoflow-structured-v1",
        provider_type: "local_deterministic",
        latency_ms: 10,
        pii_entities_protected: { email: 1, rut: 1 },
      },
    });

    render(
      <QueryClientProvider client={queryClient}>
        <ExecutionsPage />
      </QueryClientProvider>,
    );

    const execBtn = await screen.findByText("Cobranza");
    fireEvent.click(execBtn);

    const diagBtn = await screen.findByRole("button", { name: /Diagnosticar con IA/i });
    fireEvent.click(diagBtn);

    await waitFor(() => {
      expect(diagnoseSpy).toHaveBeenCalledWith("org-1", { execution_id: "exec-fail-1" });
    });

    expect(screen.getByText(/AI Debugger:/i)).toBeInTheDocument();
    expect(screen.getByText(/PII Vault activo \(2 entidades\)/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Cargar fix en Replay/i }));
    const overrideArea = screen.getByPlaceholderText('{"text": "Nuevo dato corregido"}');
    expect((overrideArea as HTMLTextAreaElement).value).toContain('"email": "ops@example.com"');
  });
});
