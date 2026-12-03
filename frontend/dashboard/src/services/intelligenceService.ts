import { apiRequest } from "@/lib/apiClient";
import type {
  AIOutputSchemaName,
  AIPlaygroundResult,
  AIProviderItem,
  AIProviderType,
  AIRoutingPolicyItem,
  AITaskType,
  AIUsageLogItem,
  AIUsageSummary,
  CopilotDiagnoseResponse,
  CopilotGenerateWorkflowResponse,
  PIIProtectionMode,
  PromptTemplateItem,
} from "@/types/intelligence";

/**
 * Lista los proveedores de IA configurados en la organización.
 */
export function fetchAIProviders(orgId: string): Promise<{ providers: AIProviderItem[] }> {
  return apiRequest<{ providers: AIProviderItem[] }>(
    `/organizations/${orgId}/intelligence/providers/`,
  );
}

/**
 * Registra un nuevo proveedor de IA con API key cifrada en backend.
 */
export function createAIProvider(
  orgId: string,
  payload: {
    name: string;
    provider_type: AIProviderType;
    model_name: string;
    endpoint_url?: string;
    api_key?: string;
    is_default?: boolean;
    monthly_token_budget?: number;
    monthly_cost_limit_usd?: string;
  },
): Promise<{ provider: AIProviderItem }> {
  return apiRequest<{ provider: AIProviderItem }>(
    `/organizations/${orgId}/intelligence/providers/`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

/**
 * Elimina un proveedor de IA de la organización.
 */
export function deleteAIProvider(orgId: string, providerId: string): Promise<void> {
  return apiRequest<void>(`/organizations/${orgId}/intelligence/providers/${providerId}/`, {
    method: "DELETE",
  });
}

/**
 * Lista las versiones de prompts registradas en la organización.
 */
export function fetchPromptTemplates(orgId: string): Promise<{ prompts: PromptTemplateItem[] }> {
  return apiRequest<{ prompts: PromptTemplateItem[] }>(
    `/organizations/${orgId}/intelligence/prompts/`,
  );
}

/**
 * Crea una nueva versión inmutable de una plantilla de prompt.
 */
export function createPromptTemplate(
  orgId: string,
  payload: {
    key: string;
    name: string;
    task_type: AITaskType;
    system_prompt: string;
    user_prompt_template: string;
    output_schema_name: AIOutputSchemaName;
  },
): Promise<{ prompt: PromptTemplateItem }> {
  return apiRequest<{ prompt: PromptTemplateItem }>(
    `/organizations/${orgId}/intelligence/prompts/`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

/**
 * Consulta métricas de consumo, costos USD e intentos bloqueados de los últimos 30 días.
 */
export function fetchAIUsageSummary(
  orgId: string,
): Promise<{ summary: AIUsageSummary; recent_logs: AIUsageLogItem[] }> {
  return apiRequest<{ summary: AIUsageSummary; recent_logs: AIUsageLogItem[] }>(
    `/organizations/${orgId}/intelligence/usage/`,
  );
}

/**
 * Ejecuta una prueba estructurada en el AI Playground con guardrails y Pydantic.
 */
export function runAIPlayground(
  orgId: string,
  payload: {
    task_type: AITaskType;
    text: string;
    prompt_template_key: string;
    output_schema_name: AIOutputSchemaName;
    provider_id?: string | null;
    pii_protection_mode?: PIIProtectionMode | null;
    use_cache?: boolean | null;
  },
): Promise<AIPlaygroundResult> {
  return apiRequest<AIPlaygroundResult>(`/organizations/${orgId}/intelligence/playground/`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

/**
 * Lista las políticas de enrutamiento Multi-LLM, Fallback y PII Vault.
 */
export function fetchAIRoutingPolicies(
  orgId: string,
): Promise<{ routing_policies: AIRoutingPolicyItem[] }> {
  return apiRequest<{ routing_policies: AIRoutingPolicyItem[] }>(
    `/organizations/${orgId}/intelligence/routing-policies/`,
  );
}

/**
 * Crea una política de enrutamiento Multi-LLM con fallbacks y PII Vault.
 */
export function createAIRoutingPolicy(
  orgId: string,
  payload: {
    name: string;
    primary_provider_id: string;
    fallback_provider_ids?: string[];
    pii_protection_mode: PIIProtectionMode;
    enable_cache: boolean;
    cache_ttl_seconds?: number;
    is_default?: boolean;
  },
): Promise<{ routing_policy: AIRoutingPolicyItem }> {
  return apiRequest<{ routing_policy: AIRoutingPolicyItem }>(
    `/organizations/${orgId}/intelligence/routing-policies/`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

/**
 * Elimina una política de enrutamiento IA.
 */
export function deleteAIRoutingPolicy(orgId: string, policyId: string): Promise<void> {
  return apiRequest<void>(`/organizations/${orgId}/intelligence/routing-policies/${policyId}/`, {
    method: "DELETE",
  });
}

/**
 * Genera un borrador DAG validado y tests sandbox sugeridos usando AI Flow Copilot.
 */
export function generateWorkflowWithCopilot(
  orgId: string,
  payload: {
    prompt: string;
    provider_id?: string | null;
    pii_protection_mode?: PIIProtectionMode | null;
  },
): Promise<CopilotGenerateWorkflowResponse> {
  return apiRequest<CopilotGenerateWorkflowResponse>(
    `/organizations/${orgId}/intelligence/copilot/generate-workflow/`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

/**
 * Diagnostica una ejecución fallida o evento DLQ mediante AI Debugger protegido con PII Vault.
 */
export function diagnoseExecutionWithAI(
  orgId: string,
  payload: {
    execution_id?: string;
    dlq_event_id?: string;
    provider_id?: string | null;
    pii_protection_mode?: "vault_reversible" | "mask_irreversible" | null;
  },
): Promise<CopilotDiagnoseResponse> {
  return apiRequest<CopilotDiagnoseResponse>(
    `/organizations/${orgId}/intelligence/copilot/diagnose/`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}
