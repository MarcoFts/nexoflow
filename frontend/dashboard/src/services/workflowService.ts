import { apiRequest } from "@/lib/apiClient";
import type {
  NodeTypeCatalogItem,
  WorkflowAssertionItem,
  WorkflowGraphDefinition,
  WorkflowScheduleRecord,
  WorkflowShadowReport,
  WorkflowStatus,
  WorkflowSummary,
  WorkflowTestCaseRecord,
  WorkflowTestRunRecord,
  WorkflowTestSuiteSummary,
  WorkflowValidationResult,
  WorkflowVersion,
} from "@/types/workflow";

/**
 * Obtiene el catálogo oficial de los 10 tipos de nodos soportados.
 */
export function fetchNodeTypeCatalog(
  orgId: string,
): Promise<{ node_types: NodeTypeCatalogItem[] }> {
  return apiRequest<{ node_types: NodeTypeCatalogItem[] }>(
    `/organizations/${orgId}/workflows/node-types/`,
  );
}

/**
 * Lista los workflows de una organización.
 */
export function fetchWorkflows(orgId: string): Promise<{ workflows: WorkflowSummary[] }> {
  return apiRequest<{ workflows: WorkflowSummary[] }>(`/organizations/${orgId}/workflows/`);
}

/**
 * Crea un nuevo workflow con su versión inicial v1.
 */
export function createWorkflow(
  orgId: string,
  payload: { name: string; slug?: string; description?: string },
): Promise<{ workflow: WorkflowSummary; latest_version: WorkflowVersion }> {
  return apiRequest<{ workflow: WorkflowSummary; latest_version: WorkflowVersion }>(
    `/organizations/${orgId}/workflows/`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

/**
 * Obtiene el detalle de un workflow y su última versión inmutable.
 */
export function fetchWorkflowDetail(
  orgId: string,
  workflowId: string,
): Promise<{ workflow: WorkflowSummary; latest_version: WorkflowVersion | null }> {
  return apiRequest<{ workflow: WorkflowSummary; latest_version: WorkflowVersion | null }>(
    `/organizations/${orgId}/workflows/${workflowId}/`,
  );
}

/**
 * Actualiza metadatos o estado (draft/active/archived) de un workflow.
 */
export function updateWorkflow(
  orgId: string,
  workflowId: string,
  payload: {
    name?: string;
    description?: string;
    status?: WorkflowStatus;
    require_passing_tests_to_activate?: boolean;
  },
): Promise<{ workflow: WorkflowSummary }> {
  return apiRequest<{ workflow: WorkflowSummary }>(
    `/organizations/${orgId}/workflows/${workflowId}/`,
    {
      method: "PATCH",
      body: JSON.stringify(payload),
    },
  );
}

/**
 * Lista el historial completo de versiones inmutables del workflow.
 */
export function fetchWorkflowVersions(
  orgId: string,
  workflowId: string,
): Promise<{ versions: WorkflowVersion[] }> {
  return apiRequest<{ versions: WorkflowVersion[] }>(
    `/organizations/${orgId}/workflows/${workflowId}/versions/`,
  );
}

/**
 * Guarda una nueva versión inmutable del grafo DAG.
 */
export function saveWorkflowVersion(
  orgId: string,
  workflowId: string,
  payload: { definition: WorkflowGraphDefinition; changelog?: string },
): Promise<{ version: WorkflowVersion; validation: WorkflowValidationResult }> {
  return apiRequest<{ version: WorkflowVersion; validation: WorkflowValidationResult }>(
    `/organizations/${orgId}/workflows/${workflowId}/versions/`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

/**
 * Valida un grafo en el backend sin persistir versión todavía.
 */
export function validateWorkflowGraph(
  orgId: string,
  workflowId: string,
  definition: WorkflowGraphDefinition,
): Promise<WorkflowValidationResult> {
  return apiRequest<WorkflowValidationResult>(
    `/organizations/${orgId}/workflows/${workflowId}/validate/`,
    {
      method: "POST",
      body: JSON.stringify({ definition }),
    },
  );
}

/**
 * Lista todas las programaciones cron de la organización.
 */
export function fetchOrganizationSchedules(
  orgId: string,
): Promise<{ schedules: WorkflowScheduleRecord[] }> {
  return apiRequest<{ schedules: WorkflowScheduleRecord[] }>(
    `/organizations/${orgId}/workflows/schedules/`,
  );
}

/**
 * Lista las programaciones cron de un workflow específico.
 */
export function fetchWorkflowSchedules(
  orgId: string,
  workflowId: string,
): Promise<{ schedules: WorkflowScheduleRecord[] }> {
  return apiRequest<{ schedules: WorkflowScheduleRecord[] }>(
    `/organizations/${orgId}/workflows/${workflowId}/schedules/`,
  );
}

/**
 * Crea una nueva programación cron para un workflow.
 */
export function createWorkflowSchedule(
  orgId: string,
  workflowId: string,
  payload: {
    name: string;
    cron_expression: string;
    timezone_name: string;
    trigger_payload?: Record<string, unknown>;
    is_active?: boolean;
  },
): Promise<{ schedule: WorkflowScheduleRecord }> {
  return apiRequest<{ schedule: WorkflowScheduleRecord }>(
    `/organizations/${orgId}/workflows/${workflowId}/schedules/`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

/**
 * Actualiza una programación cron existente (activar/pausar o cambiar expresión).
 */
export function updateWorkflowSchedule(
  orgId: string,
  workflowId: string,
  scheduleId: string,
  payload: {
    name?: string;
    cron_expression?: string;
    timezone_name?: string;
    is_active?: boolean;
  },
): Promise<{ schedule: WorkflowScheduleRecord }> {
  return apiRequest<{ schedule: WorkflowScheduleRecord }>(
    `/organizations/${orgId}/workflows/${workflowId}/schedules/${scheduleId}/`,
    {
      method: "PATCH",
      body: JSON.stringify(payload),
    },
  );
}

/**
 * Elimina una programación cron de un workflow.
 */
export function deleteWorkflowSchedule(
  orgId: string,
  workflowId: string,
  scheduleId: string,
): Promise<void> {
  return apiRequest<void>(
    `/organizations/${orgId}/workflows/${workflowId}/schedules/${scheduleId}/`,
    {
      method: "DELETE",
    },
  );
}

/**
 * Configura la versión sombra y el porcentaje de muestreo de un workflow.
 */
export function configureWorkflowShadow(
  orgId: string,
  workflowId: string,
  payload: { shadow_version_id: string | null; shadow_sample_rate: number },
): Promise<{ workflow: WorkflowSummary }> {
  return apiRequest<{ workflow: WorkflowSummary }>(
    `/organizations/${orgId}/workflows/${workflowId}/shadow/`,
    {
      method: "PATCH",
      body: JSON.stringify(payload),
    },
  );
}

/**
 * Obtiene métricas comparadas Live vs Shadow y pares con diff JSON.
 */
export function fetchWorkflowShadowReport(
  orgId: string,
  workflowId: string,
): Promise<WorkflowShadowReport> {
  return apiRequest<WorkflowShadowReport>(
    `/organizations/${orgId}/workflows/${workflowId}/shadow-report/`,
  );
}

/**
 * Promueve la versión sombra a nueva versión de producción.
 */
export function promoteWorkflowShadow(
  orgId: string,
  workflowId: string,
): Promise<{ workflow: WorkflowSummary; version: WorkflowVersion }> {
  return apiRequest<{ workflow: WorkflowSummary; version: WorkflowVersion }>(
    `/organizations/${orgId}/workflows/${workflowId}/shadow/promote/`,
    {
      method: "POST",
      body: JSON.stringify({}),
    },
  );
}

/**
 * Lista casos de prueba declarativos de un workflow.
 */
export function fetchWorkflowTests(
  orgId: string,
  workflowId: string,
): Promise<{ test_cases: WorkflowTestCaseRecord[] }> {
  return apiRequest<{ test_cases: WorkflowTestCaseRecord[] }>(
    `/organizations/${orgId}/workflows/${workflowId}/tests/`,
  );
}

/**
 * Crea un caso de prueba unitaria declarativo para un workflow.
 */
export function createWorkflowTest(
  orgId: string,
  workflowId: string,
  payload: {
    name: string;
    description?: string;
    trigger_payload_json?: Record<string, unknown>;
    node_mocks_json?: Record<string, unknown>;
    assertions_json?: WorkflowAssertionItem[];
  },
): Promise<{ test_case: WorkflowTestCaseRecord }> {
  return apiRequest<{ test_case: WorkflowTestCaseRecord }>(
    `/organizations/${orgId}/workflows/${workflowId}/tests/`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

/**
 * Elimina un caso de prueba de un workflow.
 */
export function deleteWorkflowTest(
  orgId: string,
  workflowId: string,
  testCaseId: string,
): Promise<void> {
  return apiRequest<void>(`/organizations/${orgId}/workflows/${workflowId}/tests/${testCaseId}/`, {
    method: "DELETE",
  });
}

/**
 * Ejecuta en sandbox un caso o toda la suite de pruebas del workflow.
 */
export function runWorkflowTests(
  orgId: string,
  workflowId: string,
  payload?: { version_id?: string; test_case_id?: string },
): Promise<WorkflowTestSuiteSummary> {
  return apiRequest<WorkflowTestSuiteSummary>(
    `/organizations/${orgId}/workflows/${workflowId}/tests/run/`,
    {
      method: "POST",
      body: JSON.stringify(payload ?? {}),
    },
  );
}

/**
 * Lista los resultados recientes de pruebas ejecutadas del workflow.
 */
export function fetchWorkflowTestRuns(
  orgId: string,
  workflowId: string,
): Promise<{ runs: WorkflowTestRunRecord[] }> {
  return apiRequest<{ runs: WorkflowTestRunRecord[] }>(
    `/organizations/${orgId}/workflows/${workflowId}/tests/runs/`,
  );
}
