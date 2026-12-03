export type TransformOperation =
  | "trim"
  | "lower"
  | "upper"
  | "collapse_whitespace"
  | "normalize_email"
  | "to_number"
  | "to_boolean"
  | "default_value"
  | "mask_pii"
  | "rename";

export interface DataPipelineRule {
  field: string;
  operation: TransformOperation;
  value?: unknown;
  target_field?: string;
}

export interface DataQualityCheck {
  field: string;
  check: "required" | "type_check" | "min_value" | "max_value" | "allowed_values" | "max_length";
  value?: unknown;
  expected_type?: string;
  values?: unknown[];
}

export interface DataPipelineItem {
  id: string;
  name: string;
  slug: string;
  description: string;
  rules_json: DataPipelineRule[];
  quality_checks_json: DataQualityCheck[];
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface DataPipelineRunResult {
  run_id: string;
  records_in: number;
  records_valid: number;
  records_invalid: number;
  quality_score: string;
  normalized_records: Record<string, unknown>[];
  issues: { record_index: number; errors: { field: string; check: string; message: string }[] }[];
}

export type ApprovalStatus = "pending" | "approved" | "rejected" | "expired" | "cancelled";

export interface ApprovalVoteRecord {
  actor_id: string;
  email: string;
  decision: "approved" | "rejected";
  comment: string;
  channel: string;
  decided_at: string;
}

export interface ApprovalRequestItem {
  id: string;
  execution_id: string;
  execution_status: string;
  workflow_name: string;
  node_id: string;
  required_role: string;
  required_approvals?: number;
  decisions_json?: ApprovalVoteRecord[];
  escalation_role?: string;
  escalate_after_hours?: number | null;
  escalated_at?: string | null;
  instructions: string;
  status: ApprovalStatus;
  expires_at: string;
  decided_by_email: string | null;
  decided_at: string | null;
  decision_comment: string;
  created_at: string;
}

export interface NotificationItem {
  id: string;
  category: "approval" | "execution" | "security" | "system";
  title: string;
  message: string;
  resource_type: string;
  resource_id: string;
  is_read: boolean;
  read_at: string | null;
  created_at: string;
}
