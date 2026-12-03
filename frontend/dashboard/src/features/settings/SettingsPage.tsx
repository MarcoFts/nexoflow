import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ShieldCheck, Trash2 } from "lucide-react";
import { useAuth } from "@/app/AuthContext";
import { Button } from "@/components/Button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/Card";
import { ErrorAlert, LoadingSkeleton, PageHeader } from "@/components/FeedbackStates";
import { Input } from "@/components/Input";
import { StatusBadge } from "@/components/StatusBadge";
import { SystemStatusPage } from "@/features/system/SystemStatusPage";
import { ApiError } from "@/lib/apiClient";
import { fetchSessions, logoutAll, revokeSession } from "@/services/authService";
import { updateOrganization } from "@/services/organizationService";

/**
 * Configuración de la organización, sesiones activas y diagnóstico de plataforma.
 */
export function SettingsPage() {
  const { activeOrganization, activeOrgId, refreshProfile, logout } = useAuth();
  const queryClient = useQueryClient();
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
        description="Configuración de la organización, sesiones de seguridad y estado de servicios."
      />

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
                      <p className="truncate text-sm font-medium text-slate-200">
                        {session.user_agent || "Cliente HTTP / Navegador"}
                      </p>
                      {session.is_current && <StatusBadge status="ok" label="Actual" />}
                      {session.revoked_at && <StatusBadge status="error" label="Revocada" />}
                    </div>
                    <p className="text-xs text-slate-400">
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
    </div>
  );
}
