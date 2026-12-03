import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import * as AuthContextModule from "@/app/AuthContext";
import { IntegrationsPage } from "@/features/integrations/IntegrationsPage";
import * as integrationService from "@/services/integrationService";
import * as workflowService from "@/services/workflowService";

describe("IntegrationsPage", () => {
  it("lista conectores, permite probarlos y crear un webhook entrante mostrando el secreto una vez", async () => {
    vi.spyOn(AuthContextModule, "useAuth").mockReturnValue({
      status: "authenticated",
      user: {
        id: "u1",
        email: "dev@acme.com",
        full_name: "Developer",
        is_platform_admin: false,
        is_email_verified: true,
        created_at: "2026-12-02T00:00:00Z",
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

    vi.spyOn(integrationService, "fetchIntegrations").mockResolvedValue({
      integrations: [
        {
          id: "int-1",
          name: "CRM Corporativo",
          slug: "crm-corporativo",
          integration_type: "rest_api",
          status: "active",
          description: "",
          config_json: { base_url: "https://api.example.com" },
          secret_keys: ["bearer_token"],
          secret_key_version: "v1",
          last_tested_at: null,
          last_test_ok: null,
          last_test_message: "",
          created_at: "2026-12-02T10:00:00Z",
          updated_at: "2026-12-02T10:00:00Z",
        },
      ],
    });

    vi.spyOn(integrationService, "fetchWebhookEndpoints").mockResolvedValue({
      webhook_endpoints: [],
    });

    vi.spyOn(integrationService, "fetchWebhookDeliveries").mockResolvedValue({
      deliveries: [],
    });

    vi.spyOn(workflowService, "fetchWorkflows").mockResolvedValue({
      workflows: [
        {
          id: "wf-1",
          organization_id: "org-1",
          name: "Onboarding",
          slug: "onboarding",
          description: "",
          status: "draft",
          current_version_number: 1,
          created_at: "2026-12-02T10:00:00Z",
          updated_at: "2026-12-02T10:00:00Z",
        },
      ],
    });

    const testSpy = vi.spyOn(integrationService, "testIntegration").mockResolvedValue({
      result: { ok: true, message: "Respuesta HTTPS 200", status_code: 200 },
      integration: {
        id: "int-1",
        name: "CRM Corporativo",
        slug: "crm-corporativo",
        integration_type: "rest_api",
        status: "active",
        description: "",
        config_json: { base_url: "https://api.example.com" },
        secret_keys: ["bearer_token"],
        secret_key_version: "v1",
        last_tested_at: "2026-12-02T12:00:00Z",
        last_test_ok: true,
        last_test_message: "Respuesta HTTPS 200",
        created_at: "2026-12-02T10:00:00Z",
        updated_at: "2026-12-02T12:00:00Z",
      },
    });

    const createWebhookSpy = vi
      .spyOn(integrationService, "createWebhookEndpoint")
      .mockResolvedValue({
        webhook_endpoint: {
          id: "wh-1",
          name: "Shopify Orders",
          workflow_id: "wf-1",
          workflow_name: "Onboarding",
          public_token: "tok-public-123",
          ingest_url: "/api/v1/webhooks/organizations/org-1/ingest/tok-public-123/",
          is_active: true,
          replay_window_seconds: 300,
          last_triggered_at: null,
          created_at: "2026-12-02T12:00:00Z",
        },
        signing_secret: "whsec_secret_once_999",
      });

    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={queryClient}>
        <IntegrationsPage />
      </QueryClientProvider>,
    );

    await waitFor(() => {
      expect(screen.getByText("CRM Corporativo")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Probar/i }));
    await waitFor(() => {
      expect(testSpy).toHaveBeenCalledWith("org-1", "int-1");
      expect(screen.getByText(/Prueba finalizada: Respuesta HTTPS 200/i)).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText("Nombre del webhook"), {
      target: { value: "Shopify Orders" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Generar endpoint HMAC/i }));

    await waitFor(() => {
      expect(createWebhookSpy).toHaveBeenCalledWith("org-1", {
        name: "Shopify Orders",
        workflow_id: "wf-1",
      });
      expect(screen.getByText(/whsec_secret_once_999/)).toBeInTheDocument();
    });
  });
});
