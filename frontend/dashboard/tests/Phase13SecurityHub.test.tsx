import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { LoginPage } from "@/features/auth/LoginPage";
import { SettingsPage } from "@/features/settings/SettingsPage";
import * as securityService from "@/services/securityService";

const mockNavigate = vi.fn();
const mockLogin = vi.fn();
const mockCompleteMfaLogin = vi.fn();

vi.mock("react-router", async () => {
  const actual = await vi.importActual<typeof import("react-router")>("react-router");
  return {
    ...actual,
    useNavigate: () => mockNavigate,
  };
});

vi.mock("@/app/AuthContext", () => ({
  useAuth: () => ({
    activeOrgId: "org-1",
    activeOrganization: {
      organization_id: "org-1",
      name: "Acme Enterprise",
      slug: "acme-enterprise",
      role: "owner",
    },
    refreshProfile: vi.fn(),
    logout: vi.fn(),
    login: mockLogin,
    completeMfaLogin: mockCompleteMfaLogin,
  }),
}));

vi.mock("@/services/authService", () => ({
  fetchSessions: vi.fn().mockResolvedValue({ sessions: [] }),
  logoutAll: vi.fn().mockResolvedValue({ revoked_sessions: 1 }),
  revokeSession: vi.fn().mockResolvedValue(undefined),
  startSsoOidc: vi.fn(),
}));

vi.mock("@/services/healthService", () => ({
  fetchSystemHealth: vi.fn().mockResolvedValue({
    status: "ok",
    services: { database: "ok", redis: "ok" },
    timestamp: "2026-12-03T12:00:00Z",
  }),
}));

const mockCreateAPIKey = vi.fn().mockResolvedValue({
  api_key: {
    id: "k1",
    name: "CI Key",
    key_prefix: "nxf_live_12345678",
    scopes: ["workflows:read", "workflows:execute"],
    allowed_workflow_ids: [],
    expires_at: null,
    last_used_at: null,
    revoked_at: null,
    created_at: "2026-12-03T12:00:00Z",
  },
  raw_key: "nxf_live_1234567890_secret_once",
});

const mockVerifyAuditChain = vi.fn().mockResolvedValue({
  verification: {
    is_valid: true,
    total_entries: 5,
    verified_entries: 5,
    first_broken_id: null,
    reason: "Cadena criptográfica íntegra.",
    last_hash: "abc123",
  },
});

vi.mock("@/services/securityService", () => ({
  fetchMFADevices: vi.fn().mockResolvedValue({ devices: [], remaining_recovery_codes: 0 }),
  enrollTOTPDevice: vi.fn(),
  confirmTOTPDevice: vi.fn(),
  deleteMFADevice: vi.fn(),
  performStepUpAuth: vi.fn(),
  fetchSSOProviders: vi.fn().mockResolvedValue({ providers: [] }),
  createSSOProvider: vi.fn(),
  deleteSSOProvider: vi.fn(),
  fetchAPIKeys: vi.fn().mockResolvedValue({
    api_keys: [],
    available_scopes: ["workflows:read", "workflows:execute", "org:read"],
  }),
  createAPIKey: (...args: unknown[]) => mockCreateAPIKey(...args),
  revokeAPIKey: vi.fn(),
  fetchEgressRules: vi.fn().mockResolvedValue({ egress_allowlist_enabled: false, rules: [] }),
  updateEgressPolicy: vi.fn().mockResolvedValue({ egress_allowlist_enabled: true }),
  createEgressRule: vi.fn(),
  deleteEgressRule: vi.fn(),
  fetchKMSStatus: vi.fn().mockResolvedValue({
    active_provider: "env",
    active_kek_key_id: "v1",
    envelopes: [
      {
        id: "env1",
        key_version: 1,
        kms_provider: "env",
        kek_key_id: "v1",
        status: "active",
        rotated_at: null,
        revoked_at: null,
        created_at: "2026-12-03T12:00:00Z",
      },
    ],
  }),
  rotateOrganizationDEK: vi.fn(),
  verifyAuditChain: (...args: unknown[]) => mockVerifyAuditChain(...args),
  fetchSIEMConfigs: vi.fn().mockResolvedValue({ siem_configs: [] }),
  createSIEMConfig: vi.fn(),
  deleteSIEMConfig: vi.fn(),
}));

describe("Phase 13 Enterprise Security Hub & MFA Login", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("permite navegar por las pestañas del Security Hub, crear API Key y verificar cadena AuditLog", async () => {
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <SettingsPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    // Ir a pestaña API Keys y generar una clave
    fireEvent.click(screen.getByRole("tab", { name: "API Keys" }));
    fireEvent.change(await screen.findByLabelText("Nombre de la API Key"), {
      target: { value: "CI Key" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Generar API Key" }));

    await waitFor(() => {
      expect(mockCreateAPIKey).toHaveBeenCalledWith("org-1", {
        name: "CI Key",
        scopes: ["workflows:read", "workflows:execute"],
      });
    });
    expect(await screen.findByText("nxf_live_1234567890_secret_once")).toBeInTheDocument();

    // Ir a Auditoría & SIEM y verificar integridad
    fireEvent.click(screen.getByRole("tab", { name: "Auditoría & SIEM" }));
    fireEvent.click(await screen.findByRole("button", { name: "Verificar integridad" }));

    await waitFor(() => {
      expect(mockVerifyAuditChain).toHaveBeenCalledWith("org-1");
    });
    expect(await screen.findByText(/Cadena íntegra/i)).toBeInTheDocument();
  });

  it("soporta flujo de inicio de sesión MFA en 2 fases en LoginPage", async () => {
    mockLogin.mockResolvedValueOnce({
      mfaRequired: true,
      challengeToken: "mfa-chal-token",
      methods: ["totp"],
    });
    mockCompleteMfaLogin.mockResolvedValueOnce(undefined);

    render(
      <MemoryRouter>
        <LoginPage />
      </MemoryRouter>,
    );

    fireEvent.change(screen.getByLabelText("Correo electrónico"), {
      target: { value: "mfa@acme.cl" },
    });
    fireEvent.change(screen.getByLabelText("Contraseña"), {
      target: { value: "SuperSecurePass123!" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Iniciar sesión" }));

    const totpInput = await screen.findByLabelText("Código TOTP (6 dígitos)");
    fireEvent.change(totpInput, { target: { value: "654321" } });
    fireEvent.click(screen.getByRole("button", { name: "Verificar y entrar" }));

    await waitFor(() => {
      expect(mockCompleteMfaLogin).toHaveBeenCalledWith("mfa-chal-token", "654321", false);
    });
    expect(mockNavigate).toHaveBeenCalledWith("/", { replace: true });
  });

  it("renderiza el código QR TOTP SVG y la clave manual al configurar MFA", async () => {
    vi.mocked(securityService.enrollTOTPDevice).mockResolvedValueOnce({
      device_id: "mfa-1",
      name: "Authenticator",
      secret: "5QCH2JKDRJWFSQ4BMN6F3O2BKTVTS43L",
      otpauth_uri:
        "otpauth://totp/NexoFlow:marco%40acme.cl?secret=5QCH2JKDRJWFSQ4BMN6F3O2BKTVTS43L&issuer=NexoFlow",
    });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <SettingsPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    fireEvent.click(screen.getByRole("tab", { name: "Seguridad & MFA" }));
    fireEvent.click(await screen.findByRole("button", { name: "Configurar TOTP" }));

    const qrImg = await screen.findByRole("img", { name: "Código QR TOTP" });
    expect(qrImg).toBeInTheDocument();
    expect(qrImg.querySelector("svg")).not.toBeNull();
    expect(screen.getByText("5QCH2JKDRJWFSQ4BMN6F3O2BKTVTS43L")).toBeInTheDocument();
  });
});
