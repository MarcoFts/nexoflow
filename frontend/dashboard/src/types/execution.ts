export type ExecutionStatus =
  "pending" | "running" | "waiting_approval" | "completed" | "failed" | "cancelled";

export type ExecutionMode = "live" | "replay" | "schedule" | "dlq_replay";

export type DeadLetterSource = "workflow_execution" | "webhook_inbound" | "schedule";
export type DeadLetterStatus = "pending" | "replayed" | "discarded";

export interface LiveNodeState {
  node_id: string;
  status: ExecutionStatus;
  duration_ms?: number;
  error?: string;
}

export interface ExecutionStreamEvent {
  event: string;
  data: Record<string, unknown>;
}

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
  execution_mode?: ExecutionMode;
  parent_execution_id?: string | null;
  resumed_from_node_id?: string;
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

export interface DeadLetterEventRecord {
  id: string;
  source_type: DeadLetterSource;
  workflow_id: string | null;
  workflow_name: string | null;
  execution_id: string | null;
  replayed_execution_id: string | null;
  payload_json: Record<string, unknown>;
  error_code: string;
  error_message: string;
  attempt_count: number;
  status: DeadLetterStatus;
  resolved_by_email: string | null;
  resolved_at: string | null;
  created_at: string;
}
