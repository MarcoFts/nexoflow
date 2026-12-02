export type OrganizationRole = "owner" | "admin" | "developer" | "operator" | "viewer";

export interface Organization {
  id: string;
  name: string;
  slug: string;
  is_active: boolean;
  settings_json: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface OrganizationMember {
  id: string;
  user_id: string;
  email: string;
  full_name: string;
  role: OrganizationRole;
  is_active: boolean;
  created_at: string;
}

export interface AuditEvent {
  id: string;
  organization_id: string | null;
  actor_id: string | null;
  actor_email: string | null;
  action: string;
  resource_type: string;
  resource_id: string;
  correlation_id: string;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface DashboardSummary {
  organization: {
    id: string;
    name: string;
    slug: string;
  };
  metrics: {
    total_workflows: number;
    recent_executions: number;
    successful_executions: number;
    failed_executions: number;
    pending_approvals: number;
    avg_execution_ms: number;
    active_members: number;
    audit_events_30d: number;
  };
  resource_usage: {
    plan: string;
    executions_used: number;
    executions_limit: number;
    active_members: number;
    members_limit: number;
  };
  audit_restricted: boolean;
  recent_activity: AuditEvent[];
}
