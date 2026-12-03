import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import * as AuthContextModule from "@/app/AuthContext";
import { IntelligencePage } from "@/features/intelligence/IntelligencePage";
import * as intelligenceService from "@/services/intelligenceService";

describe("IntelligencePage", () => {
  it("renderiza métricas de consumo IA y ejecuta una inferencia en el Playground", async () => {
    vi.spyOn(AuthContextModule, "useAuth").mockReturnValue({
      status: "authenticated",
      user: {
        id: "u1",
        email: "dev@acme.com",
        full_name: "Developer",
        is_platform_admin: false,
        is_email_verified: true,
        created_at: "2026-12-03T00:00:00Z",
      },
      organizations: [{ organization_id: "org-1", name: "Acme", slug: "acme", role: "developer" }],
      activeOrgId: "org-1",
      activeOrganization: {
        organization_id: "org-1",
        name: "Acme",
        slug: "acme",
        role: "developer",
      },
      setActiveOrgId: vi.fn(),
      login: vi.fn(),
      logout: vi.fn(),
      refreshProfile: vi.fn(),
    });

    vi.spyOn(intelligenceService, "fetchAIProviders").mockResolvedValue({
      providers: [
        {
          id: "prov-1",
          name: "Local Determinista",
          provider_type: "local_deterministic",
          model_name: "nexoflow-structured-v1",
          endpoint_url: "",
          has_api_key: false,
          secret_key_version: "",
          is_default: true,
          is_active: true,
          monthly_token_budget: 500000,
          monthly_cost_limit_usd: "25.0000",
          created_at: "2026-12-03T00:00:00Z",
        },
      ],
    });

    vi.spyOn(intelligenceService, "fetchPromptTemplates").mockResolvedValue({
      prompts: [
        {
          id: "pt-1",
          key: "invoice_extract",
          name: "Facturas",
          task_type: "extract",
          version: 1,
          system_prompt: "Extrae entidades.",
          user_prompt_template: "{{text}}",
          output_schema_name: "ExtractionOutput",
          is_active: true,
          created_at: "2026-12-03T00:00:00Z",
        },
      ],
    });

    vi.spyOn(intelligenceService, "fetchAIUsageSummary").mockResolvedValue({
      summary: {
        total_calls: 12,
        successful_calls: 11,
        blocked_injections: 1,
        total_tokens: 4500,
        total_cost_usd: "0.001250",
        avg_latency_ms: 18,
        monthly_token_budget: 500000,
        monthly_cost_limit_usd: "25.0000",
        by_task: [],
      },
      recent_logs: [],
    });

    const playgroundSpy = vi.spyOn(intelligenceService, "runAIPlayground").mockResolvedValue({
      structured_result: {
        entities: { emails: ["pagos@acme.com"], amounts: ["USD 450"] },
        missing_fields: [],
        confidence: 0.9,
      },
      usage: {
        input_tokens: 20,
        output_tokens: 30,
        total_tokens: 50,
        estimated_cost_usd: "0.000021",
        model_name: "nexoflow-structured-v1",
        provider_type: "local_deterministic",
        prompt_key: "default_extract",
        prompt_version: 1,
        latency_ms: 4,
      },
    });

    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={queryClient}>
        <IntelligencePage />
      </QueryClientProvider>,
    );

    await waitFor(() => {
      expect(screen.getByText("invoice_extract")).toBeInTheDocument();
      expect(screen.getByText("4500")).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText("Texto o evento de entrada"), {
      target: { value: "Factura USD 450 para pagos@acme.com" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Ejecutar prueba IA/i }));

    await waitFor(() => {
      expect(playgroundSpy).toHaveBeenCalledWith("org-1", {
        task_type: "extract",
        text: "Factura USD 450 para pagos@acme.com",
        prompt_template_key: "default_extract",
        output_schema_name: "ExtractionOutput",
      });
      expect(screen.getByText(/Validado Pydantic/i)).toBeInTheDocument();
      expect(screen.getAllByText(/pagos@acme\.com/).length).toBeGreaterThanOrEqual(2);
    });
  });
});
