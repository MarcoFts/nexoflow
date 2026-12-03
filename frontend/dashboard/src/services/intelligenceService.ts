import { apiRequest } from "@/lib/apiClient";
import type {
  AIOutputSchemaName,
  AIPlaygroundResult,
  AIProviderItem,
  AIProviderType,
  AITaskType,
  AIUsageLogItem,
  AIUsageSummary,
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
  },
): Promise<AIPlaygroundResult> {
  return apiRequest<AIPlaygroundResult>(`/organizations/${orgId}/intelligence/playground/`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
