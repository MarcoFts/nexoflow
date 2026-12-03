import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import { describe, expect, it, vi } from "vitest";
import * as AuthContextModule from "@/app/AuthContext";
import { FlowBuilderPage } from "@/features/workflows/FlowBuilderPage";
import { WorkflowsListPage } from "@/features/workflows/WorkflowsListPage";
import * as workflowService from "@/services/workflowService";
import type { NodeTypeCatalogItem } from "@/types/workflow";

const MOCK_CATALOG: NodeTypeCatalogItem[] = [
  "trigger",
  "http_request",
  "webhook",
  "condition",
  "transform_data",
  "ai_processing",
  "send_email",
  "approval",
  "delay",
  "end",
].map((type) => ({
  type: type as NodeTypeCatalogItem["type"],
  label: type.replace("_", " ").toUpperCase(),
  category: "Test",
  description: "Nodo de prueba",
  input_contract: { type: "object", fields: ["ctx"] },
  output_contract: { type: "object", fields: ["res"] },
  default_config: {},
}));

function mockAuth() {
  vi.spyOn(AuthContextModule, "useAuth").mockReturnValue({
    status: "authenticated",
    user: {
      id: "u1",
      email: "dev@acme.com",
      full_name: "Dev",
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
}

describe("WorkflowsListPage y FlowBuilderPage", () => {
  it("lista workflows y permite crear uno nuevo", async () => {
    mockAuth();
    vi.spyOn(workflowService, "fetchWorkflows").mockResolvedValue({
      workflows: [
        {
          id: "wf-1",
          organization_id: "org-1",
          name: "Onboarding Clientes",
          slug: "onboarding-clientes",
          description: "Flujo comercial",
          status: "draft",
          current_version_number: 1,
          created_at: "2026-12-02T00:00:00Z",
          updated_at: "2026-12-02T00:00:00Z",
        },
      ],
    });
    const createSpy = vi.spyOn(workflowService, "createWorkflow").mockResolvedValue({
      workflow: {
        id: "wf-2",
        organization_id: "org-1",
        name: "Facturación",
        slug: "facturacion",
        description: "",
        status: "draft",
        current_version_number: 1,
        created_at: "2026-12-02T00:00:00Z",
        updated_at: "2026-12-02T00:00:00Z",
      },
      latest_version: {
        id: "v1",
        version_number: 1,
        definition_json: { variables: [], nodes: [], edges: [] },
        changelog: "Versión inicial",
        is_valid: true,
        validation_errors: [],
        created_by_email: "dev@acme.com",
        created_at: "2026-12-02T00:00:00Z",
      },
    });

    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <MemoryRouter>
          <WorkflowsListPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    expect(await screen.findByText("Onboarding Clientes")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Nuevo workflow/i }));
    fireEvent.change(screen.getByLabelText(/Nombre del workflow/i), {
      target: { value: "Facturación" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Crear y abrir editor/i }));

    await waitFor(() => {
      expect(createSpy).toHaveBeenCalledWith("org-1", {
        name: "Facturación",
        description: "",
      });
    });
  });

  it("renderiza FlowBuilderPage con los 10 nodos y valida el grafo", async () => {
    mockAuth();
    vi.spyOn(workflowService, "fetchNodeTypeCatalog").mockResolvedValue({
      node_types: MOCK_CATALOG,
    });
    vi.spyOn(workflowService, "fetchWorkflowDetail").mockResolvedValue({
      workflow: {
        id: "wf-1",
        organization_id: "org-1",
        name: "Flujo DAG",
        slug: "flujo-dag",
        description: "",
        status: "draft",
        current_version_number: 1,
        created_at: "2026-12-02T00:00:00Z",
        updated_at: "2026-12-02T00:00:00Z",
      },
      latest_version: {
        id: "ver-1",
        version_number: 1,
        definition_json: {
          variables: [],
          nodes: [
            {
              id: "trigger-1",
              type: "trigger",
              label: "Inicio",
              position: { x: 100, y: 100 },
              config: {},
            },
            {
              id: "end-1",
              type: "end",
              label: "Fin",
              position: { x: 300, y: 100 },
              config: {},
            },
          ],
          edges: [{ id: "e1", source: "trigger-1", target: "end-1", label: "" }],
        },
        changelog: "v1",
        is_valid: true,
        validation_errors: [],
        created_by_email: "dev@acme.com",
        created_at: "2026-12-02T00:00:00Z",
      },
    });
    vi.spyOn(workflowService, "fetchWorkflowVersions").mockResolvedValue({ versions: [] });
    vi.spyOn(workflowService, "validateWorkflowGraph").mockResolvedValue({
      is_valid: true,
      errors: [],
      warnings: [],
      topological_order: ["trigger-1", "end-1"],
    });

    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <MemoryRouter initialEntries={["/workflows/wf-1"]}>
          <Routes>
            <Route path="/workflows/:workflowId" element={<FlowBuilderPage />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    expect(await screen.findByText("Nodos (10)")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Validar flujo/i }));

    await waitFor(() => {
      expect(screen.getByText(/Grafo DAG válido/i)).toBeInTheDocument();
    });
  });
});
