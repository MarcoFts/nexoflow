import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, Ban, RefreshCw, RotateCcw } from "lucide-react";
import { useAuth } from "@/app/AuthContext";
import { Button } from "@/components/Button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/Card";
import { EmptyState, ErrorAlert, LoadingSkeleton, PageHeader } from "@/components/FeedbackStates";
import { StatusBadge } from "@/components/StatusBadge";
import { OnboardingOrganizationPage } from "@/features/auth/OnboardingOrganizationPage";
import { ApiError } from "@/lib/apiClient";
import {
  cancelExecution,
  fetchExecutionDetail,
  fetchExecutions,
  retryExecution,
} from "@/services/executionService";
import type { ExecutionStatus } from "@/types/execution";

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

/**
 * Execution Center: supervisión, trazabilidad por nodo, cancelación y reintentos.
 */
export function ExecutionsPage() {
  const { activeOrgId } = useAuth();
  const queryClient = useQueryClient();
  const [statusFilter, setStatusFilter] = useState<ExecutionStatus | "all">("all");
  const [selectedExecutionId, setSelectedExecutionId] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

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

  const cancelMutation = useMutation({
    mutationFn: (executionId: string) => cancelExecution(activeOrgId!, executionId),
    onSuccess: async () => {
      setActionError(null);
      await queryClient.invalidateQueries({
        queryKey: ["organizations", activeOrgId, "executions"],
      });
    },
    onError: (err) => {
      setActionError(err instanceof ApiError ? err.message : "No se pudo cancelar la ejecución.");
    },
  });

  const retryMutation = useMutation({
    mutationFn: (executionId: string) => retryExecution(activeOrgId!, executionId),
    onSuccess: async () => {
      setActionError(null);
      await queryClient.invalidateQueries({
        queryKey: ["organizations", activeOrgId, "executions"],
      });
    },
    onError: (err) => {
      setActionError(err instanceof ApiError ? err.message : "No se pudo reintentar la ejecución.");
    },
  });

  if (!activeOrgId) {
    return <OnboardingOrganizationPage />;
  }

  const executions = listQuery.data?.executions ?? [];
  const selectedDetail = detailQuery.data?.execution ?? null;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Executions"
        description="Supervisa ejecuciones, inspecciona cada nodo y gestiona cancelaciones o reintentos."
        actions={
          <Button
            variant="secondary"
            onClick={() => void listQuery.refetch()}
            loading={listQuery.isFetching}
          >
            <RefreshCw
              className={`h-4 w-4 ${listQuery.isFetching ? "animate-spin" : ""}`}
              aria-hidden="true"
            />
            Actualizar
          </Button>
        }
      />

      {actionError && <ErrorAlert title="Operación rechazada" message={actionError} />}

      {/* Filtros por estado */}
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
          {/* Listado de ejecuciones */}
          <Card className="lg:col-span-2">
            <CardHeader>
              <CardTitle>Historial ({executions.length})</CardTitle>
              <CardDescription>Selecciona una ejecución para inspeccionar nodos.</CardDescription>
            </CardHeader>
            <CardContent className="p-0">
              <ul className="divide-y divide-slate-800/70">
                {executions.map((exec) => {
                  const isSelected = selectedExecutionId === exec.id;
                  return (
                    <li key={exec.id}>
                      <button
                        type="button"
                        onClick={() => setSelectedExecutionId(exec.id)}
                        className={`w-full px-4 py-3.5 text-left transition ${
                          isSelected ? "bg-orange-500/10" : "hover:bg-white/[0.07]/40"
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="truncate text-sm font-medium text-white">
                            {exec.workflow_name}
                          </span>
                          <StatusBadge status={mapBadgeStatus(exec.status)} label={exec.status} />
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

          {/* Detalle y trazabilidad por nodo */}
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
                        <Button
                          variant="secondary"
                          onClick={() => retryMutation.mutate(selectedDetail.id)}
                          loading={retryMutation.isPending}
                        >
                          <RotateCcw className="h-3.5 w-3.5" />
                          Reintentar
                        </Button>
                      )}
                    </div>
                  </div>

                  <ul className="space-y-2.5">
                    {selectedDetail.node_executions.map((node) => (
                      <li
                        key={node.id}
                        className="rounded-lg border border-white/[0.08] bg-[#0B0B0D]/50 p-3 text-xs"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-white">
                            {node.node_label || node.node_id} ({node.node_type})
                          </span>
                          <StatusBadge status={mapBadgeStatus(node.status)} label={node.status} />
                        </div>
                        <p className="mt-1 text-zinc-400">
                          Intentos: {node.attempt_count} · Duración: {node.duration_ms} ms
                        </p>
                        {Object.keys(node.output_json).length > 0 && (
                          <pre className="mt-2 overflow-x-auto rounded bg-[#121215] p-2 text-[11px] text-zinc-300">
                            {JSON.stringify(node.output_json, null, 2)}
                          </pre>
                        )}
                        {node.error_message && (
                          <p className="mt-2 text-rose-300">{node.error_message}</p>
                        )}
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
