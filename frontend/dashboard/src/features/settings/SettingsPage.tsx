import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ShieldCheck, Trash2 } from "lucide-react";
import { useAuth } from "@/app/AuthContext";
import { Button } from "@/components/Button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/Card";
import { ErrorAlert, LoadingSkeleton, PageHeader } from "@/components/FeedbackStates";
import { Input } from "@/components/Input";
import { StatusBadge } from "@/components/StatusBadge";
import {
  APIKeysPanel,
  AuditAndSIEMPanel,
  EgressFirewallPanel,
  KMSPanel,
  MFASecurityPanel,
  SSOPanel,
  StepUpModal,
} from "@/features/settings/SecurityHubPanels";
import { SystemStatusPage } from "@/features/system/SystemStatusPage";
import { ApiError } from "@/lib/apiClient";
import { fetchSessions, logoutAll, revokeSession } from "@/services/authService";
import { updateOrganization } from "@/services/organizationService";

type SettingsTab = "general" | "mfa" | "sso" | "api-keys" | "egress" | "kms" | "audit-siem";

const SETTINGS_TABS: Array<{ id: SettingsTab; label: string }> = [
  { id: "general", label: "General & Sesiones" },
  { id: "mfa", label: "Seguridad & MFA" },
  { id: "sso", label: "SSO OIDC" },
  { id: "api-keys", label: "API Keys" },
  { id: "egress", label: "Egress Firewall" },
  { id: "kms", label: "Cifrado & KMS" },
  { id: "audit-siem", label: "Auditoría & SIEM" },
];

/**
 * Configuración de la organización, sesiones activas y Security Hub Enterprise.
 */
export function SettingsPage() {
  const { activeOrganization, activeOrgId, refreshProfile, logout } = useAuth();
  const queryClient = useQueryClient();
  const [activeTab, setActiveTab] = useState<SettingsTab>("general");
  const [stepUpOpen, setStepUpOpen] = useState(false);
  const [orgName, setOrgName] = useState(activeOrganization?.name ?? "");
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const sessionsQuery = useQuery({
    queryKey: ["auth", "sessions"],
    queryFn: fetchSessions,
  });

  const updateOrgMutation = useMutation({
    mutationFn: () => updateOrganization(activeOrgId!, { name: orgName }),
    onSuccess: async () => {
      setErrorMsg(null);
      setFeedback("Nombre de organización actualizado.");
      await refreshProfile();
    },
    onError: (err) => {
      setFeedback(null);
      setErrorMsg(err instanceof ApiError ? err.message : "No se pudo actualizar la organización.");
    },
  });

  const revokeMutation = useMutation({
    mutationFn: (sessionId: string) => revokeSession(sessionId),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["auth", "sessions"] });
    },
  });

  function handleSaveOrg(event: FormEvent) {
    event.preventDefault();
    if (!activeOrgId || orgName.trim().length < 2) return;
    updateOrgMutation.mutate();
  }

  async function handleLogoutAll() {
    await logoutAll();
    await logout();
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Settings"
        description="Configuración de la organización, Security Hub Enterprise y estado de servicios."
      />

      <div className="flex flex-wrap gap-2 border-b border-white/10 pb-3" role="tablist">
        {SETTINGS_TABS.map((tab) => {
          const isActive = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              role="tab"
              aria-selected={isActive}
              onClick={() => setActiveTab(tab.id)}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                isActive
                  ? "bg-orange-500/20 text-orange-200 ring-1 ring-orange-500/40"
                  : "bg-[#141418] text-zinc-400 hover:text-zinc-200"
              }`}
            >
              {tab.label}
            </button>
          );
        })}
      </div>

      {activeTab === "general" && (
        <>
          {errorMsg && <ErrorAlert message={errorMsg} />}
          {feedback && (
            <div
              role="status"
              className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-200"
            >
              {feedback}
            </div>
          )}

          {activeOrganization && (
            <Card>
              <CardHeader>
                <CardTitle>Datos de la organización</CardTitle>
                <CardDescription>Slug: {activeOrganization.slug}</CardDescription>
              </CardHeader>
              <CardContent>
                <form onSubmit={handleSaveOrg} className="flex flex-wrap items-end gap-4">
                  <div className="min-w-[260px] flex-1">
                    <Input
                      label="Nombre visible"
                      value={orgName}
                      onChange={(e) => setOrgName(e.target.value)}
                    />
                  </div>
                  <Button type="submit" loading={updateOrgMutation.isPending}>
                    Guardar cambios
                  </Button>
                </form>
              </CardContent>
            </Card>
          )}

          <Card>
            <CardHeader className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <CardTitle>Sesiones activas y dispositivos</CardTitle>
                <CardDescription>
                  Control de sesiones vinculadas a refresh tokens rotativos.
                </CardDescription>
              </div>
              <Button variant="danger" onClick={() => void handleLogoutAll()}>
                <ShieldCheck className="h-4 w-4" aria-hidden="true" />
                Cerrar todas las sesiones
              </Button>
            </CardHeader>
            <CardContent>
              {sessionsQuery.isLoading ? (
                <LoadingSkeleton label="Cargando sesiones..." />
              ) : sessionsQuery.isError ? (
                <ErrorAlert
                  message="No fue posible cargar las sesiones."
                  onRetry={() => void sessionsQuery.refetch()}
                />
              ) : (
                <ul className="divide-y divide-slate-800/80">
                  {sessionsQuery.data?.sessions.map((session) => (
                    <li
                      key={session.id}
                      className="flex flex-wrap items-center justify-between gap-4 py-3"
                    >
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <p className="truncate text-sm font-medium text-zinc-200">
                            {session.user_agent || "Cliente HTTP / Navegador"}
                          </p>
                          {session.is_current && <StatusBadge status="ok" label="Actual" />}
                          {session.revoked_at && <StatusBadge status="error" label="Revocada" />}
                        </div>
                        <p className="text-xs text-zinc-400">
                          Última actividad: {new Date(session.last_seen_at).toLocaleString("es-CL")}
                        </p>
                      </div>
                      {!session.revoked_at && !session.is_current && (
                        <Button
                          variant="secondary"
                          onClick={() => revokeMutation.mutate(session.id)}
                          aria-label={`Revocar sesión ${session.id}`}
                        >
                          <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                          Revocar
                        </Button>
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>

          <SystemStatusPage />
        </>
      )}

      {activeTab === "mfa" && <MFASecurityPanel />}
      {activeTab === "sso" && activeOrgId && (
        <SSOPanel orgId={activeOrgId} onStepUpRequired={() => setStepUpOpen(true)} />
      )}
      {activeTab === "api-keys" && activeOrgId && (
        <APIKeysPanel orgId={activeOrgId} onStepUpRequired={() => setStepUpOpen(true)} />
      )}
      {activeTab === "egress" && activeOrgId && (
        <EgressFirewallPanel orgId={activeOrgId} onStepUpRequired={() => setStepUpOpen(true)} />
      )}
      {activeTab === "kms" && activeOrgId && (
        <KMSPanel orgId={activeOrgId} onStepUpRequired={() => setStepUpOpen(true)} />
      )}
      {activeTab === "audit-siem" && activeOrgId && (
        <AuditAndSIEMPanel orgId={activeOrgId} onStepUpRequired={() => setStepUpOpen(true)} />
      )}

      <StepUpModal
        open={stepUpOpen}
        onClose={() => setStepUpOpen(false)}
        onVerified={() => setFeedback("Step-Up Auth verificado. Reintenta la acción.")}
      />
    </div>
  );
}
