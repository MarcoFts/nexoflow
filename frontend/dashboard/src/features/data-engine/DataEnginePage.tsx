import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bell,
  Check,
  CheckCircle2,
  Database,
  Link2,
  Play,
  Plus,
  RefreshCw,
  Trash2,
  XCircle,
} from "lucide-react";
import { useAuth } from "@/app/AuthContext";
import { Button } from "@/components/Button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/Card";
import { EmptyState, ErrorAlert, LoadingSkeleton, PageHeader } from "@/components/FeedbackStates";
import { Input } from "@/components/Input";
import { StatusBadge } from "@/components/StatusBadge";
import { OnboardingOrganizationPage } from "@/features/auth/OnboardingOrganizationPage";
import { ApiError } from "@/lib/apiClient";
import {
  createDataPipeline,
  createSignedApprovalLink,
  decideApproval,
  deleteDataPipeline,
  fetchApprovals,
  fetchDataPipelines,
  fetchNotifications,
  markNotificationRead,
  runDataPipeline,
} from "@/services/dataEngineService";
import type { DataPipelineRunResult, TransformOperation } from "@/types/dataEngine";

/**
 * Centro de Data Engine (limpieza/calidad) y Aprobaciones Human-in-the-Loop.
 */
export function DataEnginePage() {
  const { activeOrgId } = useAuth();
  const queryClient = useQueryClient();

  const [actionError, setActionError] = useState<string | null>(null);
  const [actionSuccess, setActionSuccess] = useState<string | null>(null);
  const [approvalComments, setApprovalComments] = useState<Record<string, string>>({});
  const [signedLinks, setSignedLinks] = useState<Record<string, string>>({});

  // Formulario de pipeline declarativo
  const [pipelineName, setPipelineName] = useState("");
  const [ruleField, setRuleField] = useState("email");
  const [ruleOperation, setRuleOperation] = useState<TransformOperation>("normalize_email");
  const [requiredField, setRequiredField] = useState("email");
  const [lastRunResult, setLastRunResult] = useState<DataPipelineRunResult | null>(null);

  const approvalsQuery = useQuery({
    queryKey: ["organizations", activeOrgId, "approvals"],
    queryFn: () => fetchApprovals(activeOrgId!, "pending"),
    enabled: Boolean(activeOrgId),
  });

  const notificationsQuery = useQuery({
    queryKey: ["organizations", activeOrgId, "notifications"],
    queryFn: () => fetchNotifications(activeOrgId!),
    enabled: Boolean(activeOrgId),
  });

  const pipelinesQuery = useQuery({
    queryKey: ["organizations", activeOrgId, "data-pipelines"],
    queryFn: () => fetchDataPipelines(activeOrgId!),
    enabled: Boolean(activeOrgId),
  });

  const refreshAll = async () => {
    await queryClient.invalidateQueries({ queryKey: ["organizations", activeOrgId] });
  };

  const decideMutation = useMutation({
    mutationFn: ({
      approvalId,
      decision,
    }: {
      approvalId: string;
      decision: "approved" | "rejected";
    }) =>
      decideApproval(activeOrgId!, approvalId, {
        decision,
        comment: approvalComments[approvalId] || "",
      }),
    onSuccess: async (data) => {
      setActionError(null);
      setActionSuccess(
        data.approval.status === "approved"
          ? `Solicitud aprobada. Ejecución ${data.approval.execution_id} reanudada.`
          : data.approval.status === "pending"
            ? `Voto registrado (${data.approval.decisions_json?.filter((d) => d.decision === "approved").length ?? 1}/${data.approval.required_approvals ?? 1} para quórum).`
            : `Solicitud rechazada. Ejecución cancelada.`,
      );
      await refreshAll();
    },
    onError: (err) => {
      setActionSuccess(null);
      setActionError(err instanceof ApiError ? err.message : "No se pudo registrar la decisión.");
    },
  });

  const signedLinkMutation = useMutation({
    mutationFn: (approvalId: string) => createSignedApprovalLink(activeOrgId!, approvalId),
    onSuccess: (data, approvalId) => {
      setActionError(null);
      const origin = typeof window !== "undefined" ? window.location.origin : "";
      setSignedLinks((prev) => ({ ...prev, [approvalId]: `${origin}${data.confirm_path}` }));
      setActionSuccess("Enlace firmado de un solo uso generado.");
    },
  });

  const markReadMutation = useMutation({
    mutationFn: (notificationId: string) => markNotificationRead(activeOrgId!, notificationId),
    onSuccess: async () => {
      await refreshAll();
    },
  });

  const createPipelineMutation = useMutation({
    mutationFn: () =>
      createDataPipeline(activeOrgId!, {
        name: pipelineName.trim(),
        rules_json: ruleField.trim() ? [{ field: ruleField.trim(), operation: ruleOperation }] : [],
        quality_checks_json: requiredField.trim()
          ? [{ field: requiredField.trim(), check: "required" }]
          : [],
      }),
    onSuccess: async () => {
      setActionError(null);
      setActionSuccess("Pipeline declarativo creado correctamente.");
      setPipelineName("");
      await refreshAll();
    },
    onError: (err) => {
      setActionSuccess(null);
      setActionError(err instanceof ApiError ? err.message : "No se pudo crear el pipeline.");
    },
  });

  const runPipelineMutation = useMutation({
    mutationFn: (pipelineId: string) =>
      runDataPipeline(activeOrgId!, pipelineId, [
        { email: "  CLIENTE@ACME.COM ", amount: "150" },
        { email: "", amount: "200" },
      ]),
    onSuccess: (data) => {
      setActionError(null);
      setActionSuccess(`Lote procesado. Calidad: ${data.quality_score}%`);
      setLastRunResult(data);
    },
    onError: (err) => {
      setActionSuccess(null);
      setActionError(err instanceof ApiError ? err.message : "Error al ejecutar el pipeline.");
    },
  });

  const deletePipelineMutation = useMutation({
    mutationFn: (pipelineId: string) => deleteDataPipeline(activeOrgId!, pipelineId),
    onSuccess: async () => {
      setActionError(null);
      await refreshAll();
    },
  });

  if (!activeOrgId) {
    return <OnboardingOrganizationPage />;
  }

  const approvals = approvalsQuery.data?.approvals ?? [];
  const notifications = notificationsQuery.data?.notifications ?? [];
  const pipelines = pipelinesQuery.data?.pipelines ?? [];

  const handleCreatePipeline = (e: FormEvent) => {
    e.preventDefault();
    if (!pipelineName.trim()) return;
    createPipelineMutation.mutate();
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Data Engine & Approvals"
        description="Pipelines declarativos de limpieza/calidad de datos y centro de aprobaciones Human-in-the-Loop."
        actions={
          <Button
            variant="secondary"
            onClick={() => void refreshAll()}
            loading={approvalsQuery.isFetching || pipelinesQuery.isFetching}
          >
            <RefreshCw className="h-4 w-4" aria-hidden="true" />
            Actualizar
          </Button>
        }
      />

      {actionError && <ErrorAlert title="Operación rechazada" message={actionError} />}

      {actionSuccess && (
        <div
          role="status"
          className="flex items-center gap-2 rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-4 py-3 text-xs text-emerald-200"
        >
          <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" aria-hidden="true" />
          <span>{actionSuccess}</span>
        </div>
      )}

      {/* Aprobaciones Humanas y Notificaciones */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Aprobaciones pendientes ({approvals.length})</CardTitle>
            <CardDescription>
              Reanuda ejecuciones pausadas en Waiting Approval o cancélalas con trazabilidad.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {approvalsQuery.isLoading ? (
              <LoadingSkeleton label="Cargando aprobaciones..." />
            ) : approvals.length === 0 ? (
              <EmptyState
                icon={<CheckCircle2 className="h-5 w-5" />}
                title="Sin aprobaciones pendientes"
                description="Cuando un workflow alcance un nodo Approval aparecerá aquí para decisión."
              />
            ) : (
              <ul className="space-y-3">
                {approvals.map((app) => (
                  <li
                    key={app.id}
                    className="space-y-3 rounded-lg border border-white/[0.08] bg-[#0B0B0D]/60 p-3 text-xs"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-white">
                        {app.workflow_name} · {app.node_id}
                      </span>
                      <div className="flex flex-wrap items-center gap-1.5">
                        {(app.required_approvals ?? 1) > 1 && (
                          <StatusBadge
                            status="loading"
                            label={`Quórum: ${
                              app.decisions_json?.filter((d) => d.decision === "approved").length ??
                              0
                            }/${app.required_approvals}`}
                          />
                        )}
                        {app.escalated_at && <StatusBadge status="error" label="SLA Escalado" />}
                        <StatusBadge status="degraded" label={`Rol: ${app.required_role}`} />
                      </div>
                    </div>
                    <p className="text-zinc-300">{app.instructions || "Revisar continuidad."}</p>
                    <Input
                      label="Comentario de decisión"
                      placeholder="Aprobado tras revisión operativa"
                      value={approvalComments[app.id] || ""}
                      onChange={(e) =>
                        setApprovalComments((prev) => ({ ...prev, [app.id]: e.target.value }))
                      }
                    />
                    <div className="flex flex-wrap gap-2">
                      <Button
                        onClick={() =>
                          decideMutation.mutate({ approvalId: app.id, decision: "approved" })
                        }
                        loading={decideMutation.isPending}
                      >
                        <Check className="h-3.5 w-3.5" aria-hidden="true" />
                        Aprobar y reanudar
                      </Button>
                      <Button
                        variant="danger"
                        onClick={() =>
                          decideMutation.mutate({ approvalId: app.id, decision: "rejected" })
                        }
                        loading={decideMutation.isPending}
                      >
                        <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
                        Rechazar
                      </Button>
                      <Button
                        variant="secondary"
                        onClick={() => signedLinkMutation.mutate(app.id)}
                        loading={signedLinkMutation.isPending}
                      >
                        <Link2 className="h-3.5 w-3.5" aria-hidden="true" />
                        Enlace firmado
                      </Button>
                    </div>
                    {signedLinks[app.id] && (
                      <div className="rounded border border-orange-500/30 bg-orange-500/10 p-2 font-mono text-[11px] break-all text-orange-200">
                        {signedLinks[app.id]}
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Bell className="h-4 w-4 text-orange-400" aria-hidden="true" />
              Notificaciones ({notifications.filter((n) => !n.is_read).length} sin leer)
            </CardTitle>
            <CardDescription>
              Alertas de aprobaciones, ejecuciones y eventos de gobernanza.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {notifications.length === 0 ? (
              <p className="text-xs text-zinc-400">Sin notificaciones registradas todavía.</p>
            ) : (
              <ul className="divide-y divide-slate-800 rounded-lg border border-white/[0.08] text-xs">
                {notifications.slice(0, 8).map((notif) => (
                  <li
                    key={notif.id}
                    className="flex items-center justify-between gap-2 px-3 py-2.5"
                  >
                    <div>
                      <p className={notif.is_read ? "text-zinc-400" : "font-semibold text-white"}>
                        {notif.title}
                      </p>
                      <p className="text-zinc-400">{notif.message}</p>
                    </div>
                    {!notif.is_read && (
                      <Button variant="secondary" onClick={() => markReadMutation.mutate(notif.id)}>
                        Marcar leída
                      </Button>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Data Engine Pipelines */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Database className="h-4 w-4 text-orange-400" aria-hidden="true" />
            Pipelines declarativos de Data Engine
          </CardTitle>
          <CardDescription>
            Normaliza campos, enmascara PII y valida calidad de datos sin código arbitrario.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <form onSubmit={handleCreatePipeline} className="grid gap-3 md:grid-cols-4">
            <Input
              label="Nombre del pipeline"
              placeholder="Limpieza Clientes"
              value={pipelineName}
              onChange={(e) => setPipelineName(e.target.value)}
              required
            />
            <Input
              label="Campo a transformar"
              value={ruleField}
              onChange={(e) => setRuleField(e.target.value)}
            />
            <div className="space-y-1.5">
              <label
                htmlFor="pipeline-op-select"
                className="block text-xs font-medium text-zinc-300"
              >
                Operación
              </label>
              <select
                id="pipeline-op-select"
                value={ruleOperation}
                onChange={(e) => setRuleOperation(e.target.value as TransformOperation)}
                className="w-full rounded-lg border border-white/15 bg-[#121215] px-3 py-2 text-sm text-white"
              >
                <option value="normalize_email">normalize_email</option>
                <option value="trim">trim</option>
                <option value="lower">lower</option>
                <option value="upper">upper</option>
                <option value="to_number">to_number</option>
                <option value="mask_pii">mask_pii</option>
              </select>
            </div>
            <Input
              label="Campo obligatorio (check)"
              value={requiredField}
              onChange={(e) => setRequiredField(e.target.value)}
            />
            <div className="md:col-span-4">
              <Button type="submit" loading={createPipelineMutation.isPending}>
                <Plus className="h-4 w-4" aria-hidden="true" />
                Crear pipeline
              </Button>
            </div>
          </form>

          {pipelines.length === 0 ? (
            <p className="text-xs text-zinc-400">No hay pipelines configurados todavía.</p>
          ) : (
            <ul className="divide-y divide-slate-800 rounded-lg border border-white/[0.08] text-xs">
              {pipelines.map((pl) => (
                <li
                  key={pl.id}
                  className="flex flex-wrap items-center justify-between gap-2 px-4 py-3"
                >
                  <div>
                    <p className="font-semibold text-white">{pl.name}</p>
                    <p className="text-zinc-400">
                      {pl.rules_json.length} regla(s) · {pl.quality_checks_json.length} check(s)
                    </p>
                  </div>
                  <div className="flex gap-2">
                    <Button
                      variant="secondary"
                      onClick={() => runPipelineMutation.mutate(pl.id)}
                      loading={runPipelineMutation.isPending}
                    >
                      <Play className="h-3.5 w-3.5" aria-hidden="true" />
                      Ejecutar lote de prueba
                    </Button>
                    <Button
                      variant="danger"
                      onClick={() => deletePipelineMutation.mutate(pl.id)}
                      loading={deletePipelineMutation.isPending}
                    >
                      <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                      Eliminar
                    </Button>
                  </div>
                </li>
              ))}
            </ul>
          )}

          {lastRunResult && (
            <div className="space-y-2 rounded-lg border border-white/[0.08] bg-[#0B0B0D]/70 p-4 text-xs">
              <p className="font-semibold text-white">
                Calidad: {lastRunResult.quality_score}% ({lastRunResult.records_valid}/
                {lastRunResult.records_in} válidos)
              </p>
              <pre className="overflow-x-auto rounded bg-[#121215] p-3 text-[11px] text-zinc-200">
                {JSON.stringify(lastRunResult, null, 2)}
              </pre>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
