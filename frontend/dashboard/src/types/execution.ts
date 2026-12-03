export type ExecutionStatus =
  "pending" | "running" | "waiting_approval" | "completed" | "failed" | "cancelled";

export interface NodeExecutionRecord {
  id: string;
  node_id: string;
  node_type: string;
  node_label: string;
  status: ExecutionStatus;
  attempt_count: number;
  input_json: Record<string, unknown>;
  output_json: Record<string, unknown>;
  error_message: string;
  started_at: string | null;
  finished_at: string | null;
  duration_ms: number;
}

export interface WorkflowExecutionSummary {
  id: string;
  workflow_id: string;
  workflow_name: string;
  version_number: number;
  status: ExecutionStatus;
  idempotency_key: string;
  error_message: string;
  duration_ms: number;
  retry_count: number;
  max_retries: number;
  triggered_by_email: string | null;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
}

export interface WorkflowExecutionDetail extends WorkflowExecutionSummary {
  trigger_payload: Record<string, unknown>;
  output_json: Record<string, unknown>;
  node_executions: NodeExecutionRecord[];
}
