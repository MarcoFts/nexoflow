import { apiRequest } from "@/lib/apiClient";
import type {
  ApprovalRequestItem,
  DataPipelineItem,
  DataPipelineRule,
  DataPipelineRunResult,
  DataQualityCheck,
  NotificationItem,
} from "@/types/dataEngine";

/**
 * Lista los pipelines declarativos de datos de la organización.
 */
export function fetchDataPipelines(orgId: string): Promise<{ pipelines: DataPipelineItem[] }> {
  return apiRequest<{ pipelines: DataPipelineItem[] }>(
    `/organizations/${orgId}/data-engine/pipelines/`,
  );
}

/**
 * Crea un pipeline declarativo de limpieza y calidad de datos.
 */
export function createDataPipeline(
  orgId: string,
  payload: {
    name: string;
    description?: string;
    rules_json: DataPipelineRule[];
    quality_checks_json: DataQualityCheck[];
  },
): Promise<{ pipeline: DataPipelineItem }> {
  return apiRequest<{ pipeline: DataPipelineItem }>(
    `/organizations/${orgId}/data-engine/pipelines/`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

/**
 * Elimina un pipeline de datos.
 */
export function deleteDataPipeline(orgId: string, pipelineId: string): Promise<void> {
  return apiRequest<void>(`/organizations/${orgId}/data-engine/pipelines/${pipelineId}/`, {
    method: "DELETE",
  });
}

/**
 * Ejecuta un pipeline de datos sobre un lote de registros y calcula su puntaje de calidad.
 */
export function runDataPipeline(
  orgId: string,
  pipelineId: string,
  records: Record<string, unknown>[],
): Promise<DataPipelineRunResult> {
  return apiRequest<DataPipelineRunResult>(
    `/organizations/${orgId}/data-engine/pipelines/${pipelineId}/run/`,
    {
      method: "POST",
      body: JSON.stringify({ records }),
    },
  );
}

/**
 * Lista solicitudes de aprobación humana de la organización.
 */
export function fetchApprovals(
  orgId: string,
  statusFilter = "pending",
): Promise<{ approvals: ApprovalRequestItem[] }> {
  const qs = statusFilter ? `?status=${encodeURIComponent(statusFilter)}` : "";
  return apiRequest<{ approvals: ApprovalRequestItem[] }>(
    `/organizations/${orgId}/notifications/approvals/${qs}`,
  );
}

/**
 * Aprueba o rechaza una solicitud humana pendiente, reanudando o cancelando el DAG.
 */
export function decideApproval(
  orgId: string,
  approvalId: string,
  payload: { decision: "approved" | "rejected"; comment?: string },
): Promise<{ approval: ApprovalRequestItem }> {
  return apiRequest<{ approval: ApprovalRequestItem }>(
    `/organizations/${orgId}/notifications/approvals/${approvalId}/decide/`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

/**
 * Lista notificaciones operativas recientes de la organización.
 */
export function fetchNotifications(orgId: string): Promise<{ notifications: NotificationItem[] }> {
  return apiRequest<{ notifications: NotificationItem[] }>(
    `/organizations/${orgId}/notifications/`,
  );
}

/**
 * Marca una notificación como leída.
 */
export function markNotificationRead(
  orgId: string,
  notificationId: string,
): Promise<{ notification: NotificationItem }> {
  return apiRequest<{ notification: NotificationItem }>(
    `/organizations/${orgId}/notifications/${notificationId}/read/`,
    {
      method: "POST",
      body: JSON.stringify({}),
    },
  );
}

/**
 * Emite un enlace firmado de un solo uso para aprobar o rechazar fuera del dashboard.
 */
export function createSignedApprovalLink(
  orgId: string,
  approvalId: string,
  payload: { ttl_hours?: number } = {},
): Promise<{ token: string; expires_at: string; confirm_path: string }> {
  return apiRequest<{ token: string; expires_at: string; confirm_path: string }>(
    `/organizations/${orgId}/notifications/approvals/${approvalId}/signed-link/`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

/**
 * Inspecciona una solicitud de aprobación mediante enlace firmado sin consumir el token.
 */
export function inspectSignedApprovalLink(
  orgId: string,
  token: string,
): Promise<{
  approval: ApprovalRequestItem;
  intended_user_email: string;
  expires_at: string;
}> {
  return apiRequest<{
    approval: ApprovalRequestItem;
    intended_user_email: string;
    expires_at: string;
  }>(`/approvals/organizations/${orgId}/signed/?token=${encodeURIComponent(token)}`);
}

/**
 * Confirma por POST explícito la decisión de un enlace firmado de un solo uso.
 */
export function submitSignedApprovalDecision(
  orgId: string,
  payload: { token: string; decision: "approved" | "rejected"; comment?: string },
): Promise<{ approval: ApprovalRequestItem }> {
  return apiRequest<{ approval: ApprovalRequestItem }>(
    `/approvals/organizations/${orgId}/signed/`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}
