import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  Ban,
  CalendarClock,
  Inbox,
  Play,
  RefreshCw,
  RotateCcw,
  ShieldCheck,
  Sparkles,
  Trash2,
} from "lucide-react";
import { useAuth } from "@/app/AuthContext";
import { Button } from "@/components/Button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/Card";
import { EmptyState, ErrorAlert, LoadingSkeleton, PageHeader } from "@/components/FeedbackStates";
import { StatusBadge } from "@/components/StatusBadge";
import { OnboardingOrganizationPage } from "@/features/auth/OnboardingOrganizationPage";
import { ApiError } from "@/lib/apiClient";
import {
  bulkReplayDeadLetterEvents,
  cancelExecution,
  discardDeadLetterEvent,
  fetchDeadLetterEvents,
  fetchExecutionDetail,
  fetchExecutions,
  replayDeadLetterEvent,
  replayExecutionFromNode,
  retryExecution,
} from "@/services/executionService";
import { diagnoseExecutionWithAI } from "@/services/intelligenceService";
import {
  deleteWorkflowSchedule,
  fetchOrganizationSchedules,
  updateWorkflowSchedule,
} from "@/services/workflowService";
import type { DeadLetterStatus, ExecutionStatus } from "@/types/execution";
import type { CopilotDiagnoseResponse } from "@/types/intelligence";

type ExecutionsTab = "executions" | "schedules" | "dlq";

const STATUS_FILTERS: { value: ExecutionStatus | "all"; label: string }[] = [
  { value: "all", label: "Todos" },
  { value: "pending", label: "Pending" },
  { value: "running", label: "Running" },
  { value: "waiting_approval", label: "Waiting Approval" },
  { value: "completed", label: "Completed" },
  { value: "failed", label: "Failed" },
  { value: "cancelled", label: "Cancelled" },
];

function mapBadgeStatus(status: ExecutionStatus): "ok" | "degraded" | "error" | "loading" {
  if (status === "completed") return "ok";
  if (status === "failed") return "error";
  if (status === "waiting_approval" || status === "cancelled") return "degraded";
  return "loading";
}

function mapDlqBadgeStatus(status: DeadLetterStatus): "ok" | "degraded" | "error" {
  if (status === "replayed") return "ok";
  if (status === "pending") return "error";
  return "degraded";
}

/**
 * Execution Center: supervisión, Time-Travel Replay, Cron Multi-Tenant y Dead-Letter Queue.
 */
export function ExecutionsPage() {
  const { activeOrgId } = useAuth();
  const queryClient = useQueryClient();
  const [activeTab, setActiveTab] = useState<ExecutionsTab>("executions");
  const [statusFilter, setStatusFilter] = useState<ExecutionStatus | "all">("all");
  const [selectedExecutionId, setSelectedExecutionId] = useState<string | null>(null);
  const [replayNodeId, setReplayNodeId] = useState<string | null>(null);
  const [overrideJson, setOverrideJson] = useState("");
  const [diagnosisResult, setDiagnosisResult] = useState<CopilotDiagnoseResponse | null>(null);
  const [actionMessage, setActionMessage] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const diagnoseMutation = useMutation({
    mutationFn: (payload: { execution_id?: string; dlq_event_id?: string }) =>
      diagnoseExecutionWithAI(activeOrgId!, payload),
    onSuccess: (res) => {
      setActionError(null);
      setDiagnosisResult(res);
    },
    onError: (err) => {
      setActionError(
        err instanceof ApiError ? err.message : "No se pudo ejecutar AI Debugger sobre el fallo.",
      );
    },
  });

  const listQuery = useQuery({
    queryKey: ["organizations", activeOrgId, "executions", statusFilter],
    queryFn: () => fetchExecutions(activeOrgId!, statusFilter),
    enabled: Boolean(activeOrgId),
  });

  const detailQuery = useQuery({
    queryKey: ["organizations", activeOrgId, "executions", "detail", selectedExecutionId],
    queryFn: () => fetchExecutionDetail(activeOrgId!, selectedExecutionId!),
    enabled: Boolean(activeOrgId && selectedExecutionId),
  });

  const schedulesQuery = useQuery({
    queryKey: ["organizations", activeOrgId, "workflows", "schedules"],
    queryFn: () => fetchOrganizationSchedules(activeOrgId!),
    enabled: Boolean(activeOrgId && activeTab === "schedules"),
  });

  const dlqQuery = useQuery({
    queryKey: ["organizations", activeOrgId, "executions", "dlq"],
    queryFn: () => fetchDeadLetterEvents(activeOrgId!, "all"),
    enabled: Boolean(activeOrgId && activeTab === "dlq"),
  });

  const refreshExecutions = async () => {
    await queryClient.invalidateQueries({
      queryKey: ["organizations", activeOrgId, "executions"],
    });
  };

  const cancelMutation = useMutation({
    mutationFn: (executionId: string) => cancelExecution(activeOrgId!, executionId),
    onSuccess: async () => {
      setActionError(null);
      await refreshExecutions();
    },
    onError: (err) => {
      setActionError(err instanceof ApiError ? err.message : "No se pudo cancelar la ejecución.");
    },
  });

  const retryMutation = useMutation({
    mutationFn: (executionId: string) => retryExecution(activeOrgId!, executionId),
    onSuccess: async () => {
      setActionError(null);
      await refreshExecutions();
    },
    onError: (err) => {
      setActionError(err instanceof ApiError ? err.message : "No se pudo reintentar la ejecución.");
    },
  });

  const replayNodeMutation = useMutation({
    mutationFn: ({ executionId, nodeId }: { executionId: string; nodeId: string }) => {
      let parsedOverride: Record<string, unknown> | undefined;
      if (overrideJson.trim()) {
        const parsed = JSON.parse(overrideJson.trim()) as unknown;
        if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
          throw new Error("El override debe ser un objeto JSON válido.");
        }
        parsedOverride = parsed as Record<string, unknown>;
      }
      return replayExecutionFromNode(activeOrgId!, executionId, nodeId, parsedOverride);
    },
    onSuccess: async (data) => {
      setActionError(null);
      setReplayNodeId(null);
      setOverrideJson("");
      setSelectedExecutionId(data.execution.id);
      setActionMessage(
        `Replay ${data.execution.id} iniciado desde nodo ${data.execution.resumed_from_node_id}.`,
      );
      await refreshExecutions();
    },
    onError: (err) => {
      setActionMessage(null);
      setActionError(
        err instanceof Error ? err.message : "No se pudo ejecutar el replay desde el nodo.",
      );
    },
  });

  const toggleScheduleMutation = useMutation({
    mutationFn: ({
      workflowId,
      scheduleId,
      isActive,
    }: {
      workflowId: string;
      scheduleId: string;
      isActive: boolean;
    }) => updateWorkflowSchedule(activeOrgId!, workflowId, scheduleId, { is_active: isActive }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: ["organizations", activeOrgId, "workflows", "schedules"],
      });
    },
  });

  const deleteScheduleMutation = useMutation({
    mutationFn: ({ workflowId, scheduleId }: { workflowId: string; scheduleId: string }) =>
      deleteWorkflowSchedule(activeOrgId!, workflowId, scheduleId),
    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: ["organizations", activeOrgId, "workflows", "schedules"],
      });
    },
  });

  const dlqReplayMutation = useMutation({
    mutationFn: (eventId: string) => replayDeadLetterEvent(activeOrgId!, eventId),
    onSuccess: async (res) => {
      setActionError(null);
      setActionMessage(`Evento re-inyectado como ejecución ${res.execution.id}.`);
      await refreshExecutions();
    },
    onError: (err) => {
      setActionError(err instanceof ApiError ? err.message : "No se pudo re-inyectar el evento.");
    },
  });

  const dlqBulkReplayMutation = useMutation({
    mutationFn: (eventIds: string[]) => bulkReplayDeadLetterEvents(activeOrgId!, eventIds),
    onSuccess: async (res) => {
      setActionError(null);
      setActionMessage(`${res.replayed_count} evento(s) DLQ re-inyectados en lote.`);
      await refreshExecutions();
    },
  });

  const dlqDiscardMutation = useMutation({
    mutationFn: (eventId: string) => discardDeadLetterEvent(activeOrgId!, eventId),
    onSuccess: async () => {
      setActionError(null);
      await refreshExecutions();
    },
  });

  if (!activeOrgId) {
    return <OnboardingOrganizationPage />;
  }

  const executions = listQuery.data?.executions ?? [];
  const selectedDetail = detailQuery.data?.execution ?? null;
  const schedules = schedulesQuery.data?.schedules ?? [];
  const dlqEvents = dlqQuery.data?.events ?? [];
  const pendingDlqIds = dlqEvents.filter((ev) => ev.status === "pending").map((ev) => ev.id);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Executions"
        description="Supervisa ejecuciones, ejecuta Time-Travel Replay, administra Cron y recupera fallos en DLQ."
        actions={
          <Button
            variant="secondary"
            onClick={() => void refreshExecutions()}
            loading={listQuery.isFetching || schedulesQuery.isFetching || dlqQuery.isFetching}
          >
            <RefreshCw
              className={`h-4 w-4 ${listQuery.isFetching ? "animate-spin" : ""}`}
              aria-hidden="true"
            />
            Actualizar
          </Button>
        }
      />

      {/* Navegación por pestañas del Execution Center */}
      <div className="flex flex-wrap gap-2 border-b border-white/[0.08] pb-3" role="tablist">
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "executions"}
          onClick={() => {
            setActiveTab("executions");
            setDiagnosisResult(null);
          }}
          className={`flex items-center gap-2 rounded-lg px-3.5 py-2 text-xs font-medium transition ${
            activeTab === "executions"
              ? "bg-orange-500/15 text-orange-200 ring-1 ring-orange-500/40"
              : "text-zinc-400 hover:bg-white/[0.05] hover:text-zinc-200"
          }`}
        >
          <Activity className="h-3.5 w-3.5" />
          Ejecuciones
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "schedules"}
          onClick={() => setActiveTab("schedules")}
          className={`flex items-center gap-2 rounded-lg px-3.5 py-2 text-xs font-medium transition ${
            activeTab === "schedules"
              ? "bg-orange-500/15 text-orange-200 ring-1 ring-orange-500/40"
              : "text-zinc-400 hover:bg-white/[0.05] hover:text-zinc-200"
          }`}
        >
          <CalendarClock className="h-3.5 w-3.5" />
          Programaciones (Cron)
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "dlq"}
          onClick={() => {
            setActiveTab("dlq");
            setDiagnosisResult(null);
          }}
          className={`flex items-center gap-2 rounded-lg px-3.5 py-2 text-xs font-medium transition ${
            activeTab === "dlq"
              ? "bg-orange-500/15 text-orange-200 ring-1 ring-orange-500/40"
              : "text-zinc-400 hover:bg-white/[0.05] hover:text-zinc-200"
          }`}
        >
          <Inbox className="h-3.5 w-3.5" />
          Dead-Letter Queue
        </button>
      </div>

      {actionError && <ErrorAlert title="Operación rechazada" message={actionError} />}
      {actionMessage && (
        <div
          role="status"
          className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-4 py-2.5 text-xs text-emerald-200"
        >
          {actionMessage}
        </div>
      )}

      {activeTab === "executions" && (
        <>
          <div
            className="flex flex-wrap gap-2"
            role="group"
            aria-label="Filtrar ejecuciones por estado"
          >
            {STATUS_FILTERS.map((opt) => (
              <button
                key={opt.value}
                type="button"
                onClick={() => setStatusFilter(opt.value)}
                className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
                  statusFilter === opt.value
                    ? "border-orange-500/50 bg-orange-500/15 text-orange-200"
                    : "border-white/[0.08] bg-[#121215] text-zinc-400 hover:border-white/15 hover:text-zinc-200"
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>

          {listQuery.isLoading ? (
            <LoadingSkeleton label="Cargando ejecuciones..." />
          ) : listQuery.isError ? (
            <ErrorAlert
              message={
                listQuery.error instanceof ApiError
                  ? listQuery.error.message
                  : "No se pudieron cargar las ejecuciones."
              }
              onRetry={() => void listQuery.refetch()}
            />
          ) : executions.length === 0 ? (
            <EmptyState
              icon={<Activity className="h-5 w-5" />}
              title="Sin ejecuciones registradas"
              description="Ejecuta un workflow desde el Flow Builder o la API para ver su trazabilidad aquí."
            />
          ) : (
            <div className="grid gap-6 lg:grid-cols-5">
              <Card className="lg:col-span-2">
                <CardHeader>
                  <CardTitle>Historial ({executions.length})</CardTitle>
                  <CardDescription>
                    Selecciona una ejecución para inspeccionar nodos.
                  </CardDescription>
                </CardHeader>
                <CardContent className="p-0">
                  <ul className="divide-y divide-slate-800/70">
                    {executions.map((exec) => {
                      const isSelected = selectedExecutionId === exec.id;
                      return (
                        <li key={exec.id}>
                          <button
                            type="button"
                            onClick={() => {
                              setSelectedExecutionId(exec.id);
                              setReplayNodeId(null);
                              setDiagnosisResult(null);
                            }}
                            className={`w-full px-4 py-3.5 text-left transition ${
                              isSelected ? "bg-orange-500/10" : "hover:bg-white/[0.07]/40"
                            }`}
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="truncate text-sm font-medium text-white">
                                {exec.workflow_name}
                              </span>
                              <div className="flex items-center gap-1.5">
                                {exec.execution_mode && exec.execution_mode !== "live" && (
                                  <span className="rounded bg-white/[0.08] px-1.5 py-0.5 font-mono text-[10px] text-zinc-300 uppercase">
                                    {exec.execution_mode}
                                  </span>
                                )}
                                <StatusBadge
                                  status={mapBadgeStatus(exec.status)}
                                  label={exec.status}
                                />
                              </div>
                            </div>
                            <div className="mt-1 flex items-center justify-between text-xs text-zinc-400">
                              <span>
                                v{exec.version_number} · {exec.duration_ms} ms
                              </span>
                              <span>{new Date(exec.created_at).toLocaleTimeString("es-CL")}</span>
                            </div>
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                </CardContent>
              </Card>

              <Card className="lg:col-span-3">
                <CardHeader>
                  <CardTitle>Trazabilidad de nodos</CardTitle>
                  <CardDescription>
                    {selectedDetail
                      ? `Ejecución ${selectedDetail.id} · Idempotency: ${selectedDetail.idempotency_key}`
                      : "Selecciona una ejecución de la izquierda."}
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  {!selectedExecutionId ? (
                    <p className="text-xs text-zinc-400">
                      Haz clic en cualquier ejecución para ver sus entradas, salidas y acciones.
                    </p>
                  ) : detailQuery.isLoading ? (
                    <LoadingSkeleton label="Cargando detalle..." />
                  ) : selectedDetail ? (
                    <div className="space-y-4">
                      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-white/[0.08] bg-[#0B0B0D]/60 p-3">
                        <div className="text-xs text-zinc-300">
                          <p>
                            Estado: <strong>{selectedDetail.status}</strong> · Reintentos:{" "}
                            {selectedDetail.retry_count}/{selectedDetail.max_retries}
                          </p>
                          {selectedDetail.resumed_from_node_id && (
                            <p className="mt-1 text-orange-300">
                              Replay desde nodo <code>{selectedDetail.resumed_from_node_id}</code>
                            </p>
                          )}
                          {selectedDetail.error_message && (
                            <p className="mt-1 text-rose-300">{selectedDetail.error_message}</p>
                          )}
                        </div>
                        <div className="flex gap-2">
                          {["pending", "running", "waiting_approval"].includes(
                            selectedDetail.status,
                          ) && (
                            <Button
                              variant="danger"
                              onClick={() => cancelMutation.mutate(selectedDetail.id)}
                              loading={cancelMutation.isPending}
                            >
                              <Ban className="h-3.5 w-3.5" />
                              Cancelar
                            </Button>
                          )}
                          {selectedDetail.status === "failed" && (
                            <>
                              <Button
                                variant="secondary"
                                onClick={() =>
                                  diagnoseMutation.mutate({ execution_id: selectedDetail.id })
                                }
                                loading={diagnoseMutation.isPending}
                              >
                                <Sparkles className="h-3.5 w-3.5" />
                                Diagnosticar con IA
                              </Button>
                              <Button
                                variant="secondary"
                                onClick={() => retryMutation.mutate(selectedDetail.id)}
                                loading={retryMutation.isPending}
                              >
                                <RotateCcw className="h-3.5 w-3.5" />
                                Reintentar
                              </Button>
                            </>
                          )}
                        </div>
                      </div>

                      {diagnosisResult &&
                        diagnosisResult.source === "execution" &&
                        diagnosisResult.target_id === selectedDetail.id && (
                          <div className="space-y-2.5 rounded-lg border border-orange-500/30 bg-orange-500/5 p-3.5 text-xs">
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <div className="flex items-center gap-2">
                                <Sparkles className="h-4 w-4 text-orange-400" />
                                <span className="font-semibold text-white">
                                  AI Debugger: {diagnosisResult.diagnosis.root_cause}
                                </span>
                              </div>
                              <div className="flex items-center gap-2">
                                <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/40 bg-emerald-500/10 px-2 py-0.5 text-[11px] text-emerald-200">
                                  <ShieldCheck className="h-3 w-3" />
                                  PII Vault activo (
                                  {Object.values(
                                    diagnosisResult.usage.pii_entities_protected ?? {},
                                  ).reduce((acc, n) => acc + n, 0)}{" "}
                                  entidades)
                                </span>
                                <StatusBadge
                                  status={
                                    diagnosisResult.diagnosis.severity === "critical" ||
                                    diagnosisResult.diagnosis.severity === "high"
                                      ? "error"
                                      : "degraded"
                                  }
                                  label={diagnosisResult.diagnosis.severity}
                                />
                              </div>
                            </div>
                            <p className="text-zinc-300">{diagnosisResult.diagnosis.explanation}</p>
                            {diagnosisResult.diagnosis.recommended_actions.length > 0 && (
                              <ul className="list-disc space-y-0.5 pl-4 text-zinc-400">
                                {diagnosisResult.diagnosis.recommended_actions.map((action) => (
                                  <li key={action}>{action}</li>
                                ))}
                              </ul>
                            )}
                            {(Object.keys(diagnosisResult.diagnosis.suggested_override_context)
                              .length > 0 ||
                              diagnosisResult.diagnosis.suggested_replay_node_id) && (
                              <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                                <span className="text-[11px] text-zinc-400">
                                  Nodo sugerido:{" "}
                                  <code className="text-orange-200">
                                    {diagnosisResult.diagnosis.suggested_replay_node_id ??
                                      selectedDetail.node_executions[0]?.node_id ??
                                      "trigger"}
                                  </code>
                                </span>
                                <Button
                                  onClick={() => {
                                    const fallbackNode =
                                      selectedDetail.node_executions.find(
                                        (n) => n.status === "failed",
                                      )?.node_id ??
                                      selectedDetail.node_executions[0]?.node_id ??
                                      null;
                                    const targetNode =
                                      diagnosisResult.diagnosis.suggested_replay_node_id ??
                                      fallbackNode;
                                    if (targetNode) {
                                      setReplayNodeId(targetNode);
                                    }
                                    setOverrideJson(
                                      JSON.stringify(
                                        diagnosisResult.diagnosis.suggested_override_context,
                                        null,
                                        2,
                                      ),
                                    );
                                  }}
                                >
                                  <Play className="h-3 w-3" />
                                  Cargar fix en Replay
                                </Button>
                              </div>
                            )}
                          </div>
                        )}

                      <ul className="space-y-2.5">
                        {selectedDetail.node_executions.map((node) => {
                          const canReplay = ["failed", "completed", "cancelled"].includes(
                            selectedDetail.status,
                          );
                          const isEditingOverride = replayNodeId === node.node_id;
                          return (
                            <li
                              key={node.id}
                              className="rounded-lg border border-white/[0.08] bg-[#0B0B0D]/50 p-3 text-xs"
                            >
                              <div className="flex items-center justify-between gap-2">
                                <span className="font-semibold text-white">
                                  {node.node_label || node.node_id} ({node.node_type})
                                </span>
                                <div className="flex items-center gap-2">
                                  {canReplay && (
                                    <button
                                      type="button"
                                      onClick={() =>
                                        setReplayNodeId(isEditingOverride ? null : node.node_id)
                                      }
                                      className="rounded border border-orange-500/30 bg-orange-500/10 px-2 py-0.5 text-[11px] font-medium text-orange-200 hover:bg-orange-500/20"
                                    >
                                      Reanudar desde aquí
                                    </button>
                                  )}
                                  <StatusBadge
                                    status={mapBadgeStatus(node.status)}
                                    label={node.status}
                                  />
                                </div>
                              </div>
                              <p className="mt-1 text-zinc-400">
                                Intentos: {node.attempt_count} · Duración: {node.duration_ms} ms
                              </p>
                              {isEditingOverride && (
                                <div className="mt-2.5 space-y-2 rounded-lg border border-orange-500/30 bg-[#121215] p-2.5">
                                  <label className="block text-[11px] text-zinc-300">
                                    Override de contexto JSON (opcional)
                                  </label>
                                  <textarea
                                    rows={3}
                                    value={overrideJson}
                                    onChange={(e) => setOverrideJson(e.target.value)}
                                    placeholder='{"text": "Nuevo dato corregido"}'
                                    className="w-full rounded border border-white/[0.08] bg-[#0B0B0D] p-2 font-mono text-[11px] text-zinc-200"
                                  />
                                  <div className="flex justify-end gap-2">
                                    <Button
                                      variant="secondary"
                                      onClick={() => setReplayNodeId(null)}
                                    >
                                      Cancelar
                                    </Button>
                                    <Button
                                      onClick={() =>
                                        replayNodeMutation.mutate({
                                          executionId: selectedDetail.id,
                                          nodeId: node.node_id,
                                        })
                                      }
                                      loading={replayNodeMutation.isPending}
                                    >
                                      <Play className="h-3 w-3" />
                                      Lanzar Replay
                                    </Button>
                                  </div>
                                </div>
                              )}
                              {Object.keys(node.output_json).length > 0 && (
                                <pre className="mt-2 overflow-x-auto rounded bg-[#121215] p-2 text-[11px] text-zinc-300">
                                  {JSON.stringify(node.output_json, null, 2)}
                                </pre>
                              )}
                              {node.error_message && (
                                <p className="mt-2 text-rose-300">{node.error_message}</p>
                              )}
                            </li>
                          );
                        })}
                      </ul>
                    </div>
                  ) : null}
                </CardContent>
              </Card>
            </div>
          )}
        </>
      )}

      {activeTab === "schedules" && (
        <Card>
          <CardHeader>
            <CardTitle>Programaciones Cron Multi-Tenant</CardTitle>
            <CardDescription>
              Disparo automático vía Celery Beat respetando zona horaria e idempotencia.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {schedulesQuery.isLoading ? (
              <LoadingSkeleton label="Cargando programaciones..." />
            ) : schedules.length === 0 ? (
              <EmptyState
                icon={<CalendarClock className="h-5 w-5" />}
                title="Sin programaciones cron"
                description="Crea una programación desde cualquier workflow en el Flow Builder."
              />
            ) : (
              <ul className="space-y-3">
                {schedules.map((sched) => (
                  <li
                    key={sched.id}
                    className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-white/[0.08] bg-[#0B0B0D]/60 p-3.5 text-xs"
                  >
                    <div>
                      <p className="font-semibold text-white">
                        {sched.name} ·{" "}
                        <span className="text-orange-300">{sched.workflow_name}</span>
                      </p>
                      <p className="mt-1 font-mono text-zinc-400">
                        {sched.cron_expression} ({sched.timezone_name}) · Próxima:{" "}
                        {new Date(sched.next_run_at).toLocaleString("es-CL")}
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      <StatusBadge
                        status={sched.is_active ? "ok" : "degraded"}
                        label={sched.is_active ? "Activo" : "Pausado"}
                      />
                      <Button
                        variant="secondary"
                        onClick={() =>
                          toggleScheduleMutation.mutate({
                            workflowId: sched.workflow_id,
                            scheduleId: sched.id,
                            isActive: !sched.is_active,
                          })
                        }
                      >
                        {sched.is_active ? "Pausar" : "Activar"}
                      </Button>
                      <Button
                        variant="danger"
                        aria-label={`Eliminar programación ${sched.name}`}
                        onClick={() =>
                          deleteScheduleMutation.mutate({
                            workflowId: sched.workflow_id,
                            scheduleId: sched.id,
                          })
                        }
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </Button>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      )}

      {activeTab === "dlq" && (
        <Card>
          <CardHeader className="flex flex-row items-center justify-between gap-3">
            <div>
              <CardTitle>Dead-Letter Queue ({pendingDlqIds.length} pendientes)</CardTitle>
              <CardDescription>
                Fallos capturados para inspección y re-inyección controlada.
              </CardDescription>
            </div>
            {pendingDlqIds.length > 0 && (
              <Button
                onClick={() => dlqBulkReplayMutation.mutate(pendingDlqIds)}
                loading={dlqBulkReplayMutation.isPending}
              >
                <RotateCcw className="h-3.5 w-3.5" />
                Re-inyectar lote ({pendingDlqIds.length})
              </Button>
            )}
          </CardHeader>
          <CardContent>
            {dlqQuery.isLoading ? (
              <LoadingSkeleton label="Cargando Dead-Letter Queue..." />
            ) : dlqEvents.length === 0 ? (
              <EmptyState
                icon={<Inbox className="h-5 w-5" />}
                title="Dead-Letter Queue limpia"
                description="No hay eventos fallidos pendientes de recuperación."
              />
            ) : (
              <ul className="space-y-3">
                {dlqEvents.map((ev) => (
                  <li
                    key={ev.id}
                    className="rounded-lg border border-white/[0.08] bg-[#0B0B0D]/60 p-3.5 text-xs"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <span className="font-semibold text-white">
                          {ev.workflow_name || "Sin workflow"} · {ev.source_type}
                        </span>
                        <p className="mt-1 text-rose-300">
                          {ev.error_code ? `[${ev.error_code}] ` : ""}
                          {ev.error_message}
                        </p>
                      </div>
                      <div className="flex items-center gap-2">
                        <StatusBadge status={mapDlqBadgeStatus(ev.status)} label={ev.status} />
                        <Button
                          variant="secondary"
                          onClick={() => diagnoseMutation.mutate({ dlq_event_id: ev.id })}
                          loading={diagnoseMutation.isPending}
                        >
                          <Sparkles className="h-3.5 w-3.5" />
                          Diagnosticar con IA
                        </Button>
                        {ev.status === "pending" && (
                          <>
                            <Button
                              variant="secondary"
                              onClick={() => dlqReplayMutation.mutate(ev.id)}
                              loading={dlqReplayMutation.isPending}
                            >
                              <RotateCcw className="h-3.5 w-3.5" />
                              Re-inyectar
                            </Button>
                            <Button
                              variant="danger"
                              onClick={() => dlqDiscardMutation.mutate(ev.id)}
                              loading={dlqDiscardMutation.isPending}
                            >
                              Descartar
                            </Button>
                          </>
                        )}
                      </div>
                    </div>
                    {diagnosisResult &&
                      diagnosisResult.source === "dlq" &&
                      diagnosisResult.target_id === ev.id && (
                        <div className="mt-3 space-y-2 rounded-lg border border-orange-500/30 bg-orange-500/5 p-3">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="font-semibold text-white">
                              AI Debugger: {diagnosisResult.diagnosis.root_cause}
                            </span>
                            <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/40 bg-emerald-500/10 px-2 py-0.5 text-[11px] text-emerald-200">
                              <ShieldCheck className="h-3 w-3" />
                              PII Vault activo
                            </span>
                          </div>
                          <p className="text-zinc-300">{diagnosisResult.diagnosis.explanation}</p>
                        </div>
                      )}
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
