import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import { describe, expect, it, vi } from "vitest";
import * as AuthContextModule from "@/app/AuthContext";
import { SignedApprovalConfirmPage } from "@/features/approvals/SignedApprovalConfirmPage";
import { DataEnginePage } from "@/features/data-engine/DataEnginePage";
import { IntelligencePage } from "@/features/intelligence/IntelligencePage";
import * as dataEngineService from "@/services/dataEngineService";
import * as intelligenceService from "@/services/intelligenceService";

function mockAdminAuth() {
  vi.spyOn(AuthContextModule, "useAuth").mockReturnValue({
    status: "authenticated",
    user: {
      id: "u-admin",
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
}

describe("Phase 12 Features", () => {
  it("envía modo PII Vault y caché en Playground y renderiza badges de resultado", async () => {
    mockAdminAuth();

    vi.spyOn(intelligenceService, "fetchAIProviders").mockResolvedValue({ providers: [] });
    vi.spyOn(intelligenceService, "fetchPromptTemplates").mockResolvedValue({ prompts: [] });
    vi.spyOn(intelligenceService, "fetchAIRoutingPolicies").mockResolvedValue({
      routing_policies: [],
    });
    vi.spyOn(intelligenceService, "fetchAIUsageSummary").mockResolvedValue({
      summary: {
        total_calls: 2,
        successful_calls: 2,
        blocked_injections: 0,
        cache_hits: 1,
        fallback_calls: 0,
        pii_entities_total: 3,
        total_tokens: 120,
        total_cost_usd: "0.000100",
        estimated_savings_usd: "0.000200",
        avg_latency_ms: 15,
        monthly_token_budget: 500000,
        monthly_cost_limit_usd: "25.0000",
        by_task: [],
      },
      recent_logs: [],
    });

    const playSpy = vi.spyOn(intelligenceService, "runAIPlayground").mockResolvedValue({
      structured_result: { email: "ana@acme.cl" },
      usage: {
        input_tokens: 0,
        output_tokens: 0,
        total_tokens: 0,
        estimated_cost_usd: "0.000000",
        model_name: "nexoflow-structured-v1",
        provider_type: "local_deterministic",
        prompt_key: "default_extract",
        prompt_version: 1,
        latency_ms: 1,
        cache_hit: true,
        fallback_used: false,
        pii_entities_protected: { email: 1 },
      },
    });

    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <IntelligencePage />
      </QueryClientProvider>,
    );

    fireEvent.change(await screen.findByLabelText(/PII Vault \(Privacidad IA\)/i), {
      target: { value: "vault_reversible" },
    });
    fireEvent.change(screen.getByLabelText(/Caché por hash normalizado/i), {
      target: { value: "on" },
    });
    fireEvent.change(screen.getByLabelText(/Texto o evento de entrada/i), {
      target: { value: "Contacto ana@acme.cl" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Ejecutar prueba IA/i }));

    await waitFor(() => {
      expect(playSpy).toHaveBeenCalledWith(
        "org-1",
        expect.objectContaining({
          pii_protection_mode: "vault_reversible",
          use_cache: true,
        }),
      );
    });

    expect(await screen.findByText("Cache Hit")).toBeInTheDocument();
    expect(screen.getByText("PII protegido: 1")).toBeInTheDocument();
  });

  it("muestra quórum y genera enlace firmado en DataEnginePage", async () => {
    mockAdminAuth();

    vi.spyOn(dataEngineService, "fetchDataPipelines").mockResolvedValue({ pipelines: [] });
    vi.spyOn(dataEngineService, "fetchNotifications").mockResolvedValue({ notifications: [] });
    vi.spyOn(dataEngineService, "fetchApprovals").mockResolvedValue({
      approvals: [
        {
          id: "app-1",
          execution_id: "exec-1",
          execution_status: "waiting_approval",
          workflow_name: "Pagos Críticos",
          node_id: "app_node",
          required_role: "admin",
          required_approvals: 2,
          decisions_json: [
            {
              actor_id: "u2",
              email: "op2@acme.com",
              decision: "approved",
              comment: "OK",
              channel: "dashboard",
              decided_at: "2026-12-03T00:00:00Z",
            },
          ],
          escalated_at: "2026-12-03T01:00:00Z",
          instructions: "Autorizar transferencia",
          status: "pending",
          expires_at: "2026-12-04T00:00:00Z",
          decided_by_email: null,
          decided_at: null,
          decision_comment: "",
          created_at: "2026-12-03T00:00:00Z",
        },
      ],
    });

    const linkSpy = vi.spyOn(dataEngineService, "createSignedApprovalLink").mockResolvedValue({
      token: "tok-123",
      expires_at: "2026-12-04T00:00:00Z",
      confirm_path: "/approvals/confirm?org=org-1&token=tok-123",
    });

    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <DataEnginePage />
      </QueryClientProvider>,
    );

    expect(await screen.findByText("Quórum: 1/2")).toBeInTheDocument();
    expect(screen.getByText("SLA Escalado")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Enlace firmado/i }));
    await waitFor(() => {
      expect(linkSpy).toHaveBeenCalledWith("org-1", "app-1");
    });
    expect(
      await screen.findByText(/\/approvals\/confirm\?org=org-1&token=tok-123/i),
    ).toBeInTheDocument();
  });

  it("permite confirmar decisión en SignedApprovalConfirmPage", async () => {
    vi.spyOn(dataEngineService, "inspectSignedApprovalLink").mockResolvedValue({
      approval: {
        id: "app-1",
        execution_id: "exec-1",
        execution_status: "waiting_approval",
        workflow_name: "Pagos Críticos",
        node_id: "app_node",
        required_role: "admin",
        instructions: "Confirmar pago",
        status: "pending",
        expires_at: "2026-12-04T00:00:00Z",
        decided_by_email: null,
        decided_at: null,
        decision_comment: "",
        created_at: "2026-12-03T00:00:00Z",
      },
      intended_user_email: "admin@acme.com",
      expires_at: "2026-12-04T00:00:00Z",
    });

    const submitSpy = vi
      .spyOn(dataEngineService, "submitSignedApprovalDecision")
      .mockResolvedValue({
        approval: {
          id: "app-1",
          execution_id: "exec-1",
          execution_status: "completed",
          workflow_name: "Pagos Críticos",
          node_id: "app_node",
          required_role: "admin",
          instructions: "Confirmar pago",
          status: "approved",
          expires_at: "2026-12-04T00:00:00Z",
          decided_by_email: "admin@acme.com",
          decided_at: "2026-12-03T01:00:00Z",
          decision_comment: "",
          created_at: "2026-12-03T00:00:00Z",
        },
      });

    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <MemoryRouter initialEntries={["/approvals/confirm?org=org-1&token=abcdefghijklmnop"]}>
          <Routes>
            <Route path="/approvals/confirm" element={<SignedApprovalConfirmPage />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    fireEvent.click(await screen.findByRole("button", { name: /Confirmar aprobación/i }));
    await waitFor(() => {
      expect(submitSpy).toHaveBeenCalledWith("org-1", {
        token: "abcdefghijklmnop",
        decision: "approved",
        comment: "",
      });
    });
    expect(await screen.findByText(/Decisión registrada \(approved\)/i)).toBeInTheDocument();
  });
});
