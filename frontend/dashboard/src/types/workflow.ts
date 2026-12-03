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
