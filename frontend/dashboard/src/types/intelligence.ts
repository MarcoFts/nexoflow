import type {
  WorkflowAssertionItem,
  WorkflowGraphDefinition,
  WorkflowValidationResult,
} from "@/types/workflow";

export type AIProviderType = "local_deterministic" | "openai_compatible" | "anthropic" | "gemini";

export type AITaskType = "classify" | "extract" | "summarize" | "transform";

export type PIIProtectionMode = "off" | "mask_irreversible" | "vault_reversible";

export type AIOutputSchemaName =
  | "StructuredOutput"
  | "ClassificationOutput"
  | "ExtractionOutput"
  | "SummaryOutput"
  | "TransformOutput"
  | "WorkflowCopilotOutput"
  | "ExecutionDiagnosisOutput";

export interface AIProviderItem {
  id: string;
  name: string;
  provider_type: AIProviderType;
  model_name: string;
  endpoint_url: string;
  has_api_key: boolean;
  secret_key_version: string;
  is_default: boolean;
  is_active: boolean;
  pii_protection_mode?: PIIProtectionMode;
  monthly_token_budget: number;
  monthly_cost_limit_usd: string;
  created_at: string;
}

export interface PromptTemplateItem {
  id: string;
  key: string;
  name: string;
  task_type: AITaskType;
  version: number;
  system_prompt: string;
  user_prompt_template: string;
  output_schema_name: AIOutputSchemaName;
  is_active: boolean;
  created_at: string;
}

export interface AIUsageSummary {
  total_calls: number;
  successful_calls: number;
  blocked_injections: number;
  total_tokens: number;
  total_cost_usd: string;
  cache_hits?: number;
  fallback_calls?: number;
  pii_entities_total?: number;
  estimated_savings_usd?: string;
  avg_latency_ms: number;
  monthly_token_budget: number;
  monthly_cost_limit_usd: string;
  by_task: { task_type: string; calls: number; tokens: number }[];
}

export interface AIUsageLogItem {
  id: string;
  task_type: AITaskType;
  provider_type: string;
  model_name: string;
  prompt_key: string;
  prompt_version: number;
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  estimated_cost_usd: string;
  latency_ms: number;
  succeeded: boolean;
  injection_detected: boolean;
  error_message: string;
  created_at: string;
}

export interface AIPlaygroundResult {
  structured_result: Record<string, unknown>;
  usage: {
    input_tokens: number;
    output_tokens: number;
    total_tokens: number;
    estimated_cost_usd: string;
    model_name: string;
    provider_type: string;
    prompt_key: string;
    prompt_version: number;
    latency_ms: number;
    cache_hit?: boolean;
    fallback_used?: boolean;
    estimated_savings_usd?: string;
    pii_entities_protected?: Record<string, number>;
  };
}

export interface AIRoutingPolicyItem {
  id: string;
  name: string;
  primary_provider_id: string;
  primary_provider_name: string;
  fallback_provider_ids: string[];
  pii_protection_mode: PIIProtectionMode;
  enable_cache: boolean;
  cache_ttl_seconds: number;
  is_default: boolean;
  is_active: boolean;
  created_at: string;
}

export interface CopilotSuggestedTestCase {
  name: string;
  description: string;
  input_payload: Record<string, unknown>;
  mock_responses: Record<string, unknown>;
  assertions: WorkflowAssertionItem[];
}

export interface CopilotWorkflowDraft {
  name: string;
  description: string;
  rationale: string;
  definition: WorkflowGraphDefinition;
  suggested_test_cases: CopilotSuggestedTestCase[];
}

export interface CopilotUsageTelemetry {
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  estimated_cost_usd: string;
  model_name: string;
  provider_type: string;
  latency_ms: number;
  pii_entities_protected?: Record<string, number>;
}

export interface CopilotGenerateWorkflowResponse {
  workflow_draft: CopilotWorkflowDraft;
  validation: WorkflowValidationResult;
  usage: CopilotUsageTelemetry;
}

export interface CopilotDiagnosisResult {
  root_cause: string;
  category:
    | "ssrf_egress"
    | "http_upstream"
    | "validation_data"
    | "ai_guardrail"
    | "timeout"
    | "approval_rejected"
    | "unknown";
  severity: "low" | "medium" | "high" | "critical";
  explanation: string;
  recommended_actions: string[];
  suggested_override_context: Record<string, unknown>;
  suggested_replay_node_id: string | null;
  confidence: number;
}

export interface CopilotDiagnoseResponse {
  source: "execution" | "dlq";
  target_id: string;
  diagnosis: CopilotDiagnosisResult;
  pii_protection_mode: PIIProtectionMode;
  usage: CopilotUsageTelemetry;
}
