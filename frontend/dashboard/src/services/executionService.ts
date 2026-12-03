import { apiRequest, getAccessToken, refreshSessionSingleFlight } from "@/lib/apiClient";
import { env } from "@/lib/env";
import type {
  DeadLetterEventRecord,
  DeadLetterStatus,
  ExecutionStatus,
  ExecutionStreamEvent,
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

/**
 * Time-Travel Replay: crea una nueva ejecución reanudando desde un nodo específico.
 */
export function replayExecutionFromNode(
  orgId: string,
  executionId: string,
  nodeId: string,
  overrideContext?: Record<string, unknown>,
): Promise<{ execution: WorkflowExecutionDetail }> {
  return apiRequest<{ execution: WorkflowExecutionDetail }>(
    `/organizations/${orgId}/executions/${executionId}/replay-from/${encodeURIComponent(nodeId)}/`,
    {
      method: "POST",
      body: JSON.stringify(overrideContext ? { override_context: overrideContext } : {}),
    },
  );
}

/**
 * Lista eventos capturados en la Dead-Letter Queue de la organización.
 */
export function fetchDeadLetterEvents(
  orgId: string,
  statusFilter?: DeadLetterStatus | "all",
): Promise<{ events: DeadLetterEventRecord[] }> {
  const query =
    statusFilter && statusFilter !== "all" ? `?status=${encodeURIComponent(statusFilter)}` : "";
  return apiRequest<{ events: DeadLetterEventRecord[] }>(
    `/organizations/${orgId}/executions/dlq/${query}`,
  );
}

/**
 * Re-inyecta un evento DLQ pendiente como nueva ejecución.
 */
export function replayDeadLetterEvent(
  orgId: string,
  eventId: string,
): Promise<{ event: DeadLetterEventRecord; execution: WorkflowExecutionDetail }> {
  return apiRequest<{ event: DeadLetterEventRecord; execution: WorkflowExecutionDetail }>(
    `/organizations/${orgId}/executions/dlq/${eventId}/replay/`,
    { method: "POST", body: JSON.stringify({}) },
  );
}

/**
 * Re-inyecta en lote eventos DLQ pendientes.
 */
export function bulkReplayDeadLetterEvents(
  orgId: string,
  eventIds: string[],
): Promise<{ replayed_count: number; events: DeadLetterEventRecord[] }> {
  return apiRequest<{ replayed_count: number; events: DeadLetterEventRecord[] }>(
    `/organizations/${orgId}/executions/dlq/bulk-replay/`,
    { method: "POST", body: JSON.stringify({ event_ids: eventIds }) },
  );
}

/**
 * Descarta un evento DLQ pendiente.
 */
export function discardDeadLetterEvent(
  orgId: string,
  eventId: string,
): Promise<{ event: DeadLetterEventRecord }> {
  return apiRequest<{ event: DeadLetterEventRecord }>(
    `/organizations/${orgId}/executions/dlq/${eventId}/discard/`,
    { method: "POST", body: JSON.stringify({}) },
  );
}

/**
 * Suscribe un lector SSE autenticado mediante Bearer header (nunca JWT en URL).
 */
export async function subscribeExecutionStream(
  orgId: string,
  executionId: string,
  options: {
    signal: AbortSignal;
    onEvent: (event: ExecutionStreamEvent) => void;
    onError?: (error: Error) => void;
  },
): Promise<void> {
  const url = `${env.VITE_API_BASE_URL}/organizations/${orgId}/executions/${executionId}/stream/`;

  const openStream = async () => {
    const token = getAccessToken();
    const headers = new Headers({ Accept: "text/event-stream" });
    if (token) {
      headers.set("Authorization", `Bearer ${token}`);
    }
    return fetch(url, {
      method: "GET",
      credentials: "include",
      headers,
      signal: options.signal,
    });
  };

  try {
    let response = await openStream();
    if (response.status === 401) {
      await refreshSessionSingleFlight();
      response = await openStream();
    }
    if (!response.ok || !response.body) {
      throw new Error(`Stream SSE rechazado con HTTP ${response.status}`);
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      let boundary = buffer.indexOf("\n\n");
      while (boundary !== -1) {
        const block = buffer.slice(0, boundary);
        buffer = buffer.slice(boundary + 2);
        boundary = buffer.indexOf("\n\n");

        if (!block.trim() || block.startsWith(":")) {
          continue;
        }
        let eventName = "message";
        const dataLines: string[] = [];
        for (const line of block.split("\n")) {
          if (line.startsWith("event:")) {
            eventName = line.slice(6).trim();
          } else if (line.startsWith("data:")) {
            dataLines.push(line.slice(5).trim());
          }
        }
        if (dataLines.length > 0) {
          try {
            const parsed = JSON.parse(dataLines.join("\n")) as Record<string, unknown>;
            options.onEvent({ event: eventName, data: parsed });
          } catch {
            // Ignorar tramas malformadas sin romper el stream
          }
        }
      }
    }
  } catch (err) {
    if (options.signal.aborted) {
      return;
    }
    options.onError?.(err instanceof Error ? err : new Error("Error en stream SSE."));
  }
}
