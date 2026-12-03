import { apiRequest } from "@/lib/apiClient";
import type {
  ExecutionStatus,
  WorkflowExecutionDetail,
  WorkflowExecutionSummary,
} from "@/types/execution";

/**
 * Dispara una ejecución idempotente de un workflow.
 */
export function executeWorkflow(
  orgId: string,
  workflowId: string,
  payload: { trigger_payload?: Record<string, unknown>; idempotency_key?: string } = {},
): Promise<{ created: boolean; execution: WorkflowExecutionDetail }> {
  return apiRequest<{ created: boolean; execution: WorkflowExecutionDetail }>(
    `/organizations/${orgId}/workflows/${workflowId}/execute/`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

/**
 * Lista ejecuciones de la organización con filtro opcional por estado.
 */
export function fetchExecutions(
  orgId: string,
  statusFilter?: ExecutionStatus | "all",
): Promise<{ executions: WorkflowExecutionSummary[] }> {
  const query =
    statusFilter && statusFilter !== "all" ? `?status=${encodeURIComponent(statusFilter)}` : "";
  return apiRequest<{ executions: WorkflowExecutionSummary[] }>(
    `/organizations/${orgId}/executions/${query}`,
  );
}

/**
 * Obtiene el detalle y trazabilidad por nodo de una ejecución.
 */
export function fetchExecutionDetail(
  orgId: string,
  executionId: string,
): Promise<{ execution: WorkflowExecutionDetail }> {
  return apiRequest<{ execution: WorkflowExecutionDetail }>(
    `/organizations/${orgId}/executions/${executionId}/`,
  );
}

/**
 * Cancela una ejecución pendiente, en curso o esperando aprobación.
 */
export function cancelExecution(
  orgId: string,
  executionId: string,
): Promise<{ execution: WorkflowExecutionDetail }> {
  return apiRequest<{ execution: WorkflowExecutionDetail }>(
    `/organizations/${orgId}/executions/${executionId}/cancel/`,
    { method: "POST", body: JSON.stringify({}) },
  );
}

/**
 * Reintenta una ejecución fallida preservando nodos completados.
 */
export function retryExecution(
  orgId: string,
  executionId: string,
): Promise<{ execution: WorkflowExecutionDetail }> {
  return apiRequest<{ execution: WorkflowExecutionDetail }>(
    `/organizations/${orgId}/executions/${executionId}/retry/`,
    { method: "POST", body: JSON.stringify({}) },
  );
}
