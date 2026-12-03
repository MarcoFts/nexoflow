export type WorkflowNodeType =
  | "trigger"
  | "http_request"
  | "webhook"
  | "condition"
  | "transform_data"
  | "ai_processing"
  | "send_email"
  | "approval"
  | "delay"
  | "end";

export type WorkflowStatus = "draft" | "active" | "archived";

export interface NodeTypeCatalogItem {
  type: WorkflowNodeType;
  label: string;
  category: string;
  description: string;
  input_contract: { type: string; fields: string[] };
  output_contract: { type: string; fields: string[] };
  default_config: Record<string, unknown>;
}

export interface WorkflowVariable {
  name: string;
  type: string;
  default?: string;
}

export interface WorkflowNodeDefinition {
  id: string;
  type: WorkflowNodeType;
  label: string;
  position: { x: number; y: number };
  config: Record<string, unknown>;
}

export interface WorkflowEdgeDefinition {
  id: string;
  source: string;
  target: string;
  label?: string;
}

export interface WorkflowGraphDefinition {
  variables: WorkflowVariable[];
  nodes: WorkflowNodeDefinition[];
  edges: WorkflowEdgeDefinition[];
}

export interface WorkflowSummary {
  id: string;
  organization_id: string;
  name: string;
  slug: string;
  description: string;
  status: WorkflowStatus;
  current_version_number: number;
  shadow_version_id?: string | null;
  shadow_sample_rate?: number;
  require_passing_tests_to_activate?: boolean;
  created_at: string;
  updated_at: string;
}

export interface WorkflowVersion {
  id: string;
  version_number: number;
  definition_json: WorkflowGraphDefinition;
  changelog: string;
  is_valid: boolean;
  validation_errors: string[];
  created_by_email: string | null;
  created_at: string;
}

export interface WorkflowValidationResult {
  is_valid: boolean;
  errors: string[];
  warnings: string[];
  topological_order: string[];
}

export interface WorkflowScheduleRecord {
  id: string;
  workflow_id: string;
  workflow_name: string;
  name: string;
  cron_expression: string;
  timezone_name: string;
  trigger_payload: Record<string, unknown>;
  is_active: boolean;
  next_run_at: string;
  last_run_at: string | null;
  last_execution_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface WorkflowShadowPair {
  live_execution_id: string;
  shadow_execution_id: string;
  live_status: string;
  shadow_status: string;
  live_duration_ms: number;
  shadow_duration_ms: number;
  changed_keys: string[];
  live_output: Record<string, unknown>;
  shadow_output: Record<string, unknown>;
  created_at: string;
}

export interface WorkflowShadowReport {
  shadow_version_id: string | null;
  shadow_sample_rate: number;
  summary: {
    total_pairs: number;
    live_success_rate: number;
    shadow_success_rate: number;
    live_avg_duration_ms: number;
    shadow_avg_duration_ms: number;
  };
  pairs: WorkflowShadowPair[];
}

export interface WorkflowAssertionItem {
  path: string;
  operator: "eq" | "neq" | "contains" | "gt" | "gte" | "lt" | "lte" | "exists" | "not_exists";
  expected?: unknown;
}

export interface WorkflowTestCaseRecord {
  id: string;
  workflow_id: string;
  name: string;
  description: string;
  trigger_payload_json: Record<string, unknown>;
  node_mocks_json: Record<string, unknown>;
  assertions_json: WorkflowAssertionItem[];
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface WorkflowAssertionResult extends WorkflowAssertionItem {
  actual: unknown;
  passed: boolean;
  message: string;
}

export interface WorkflowTestRunRecord {
  id: string;
  workflow_id: string;
  workflow_version_id: string;
  version_number: number;
  test_case_id: string | null;
  test_case_name: string | null;
  passed: boolean;
  duration_ms: number;
  final_status: string;
  assertions_results_json: WorkflowAssertionResult[];
  node_outputs_json: Record<string, unknown>;
  error_message: string;
  created_at: string;
}

export interface WorkflowTestSuiteSummary {
  workflow_version_id: string;
  version_number: number;
  all_passed: boolean;
  total: number;
  passed_count: number;
  failed_count: number;
  runs: WorkflowTestRunRecord[];
}
