export interface AnalyticsReportKpis {
  total_executions: number;
  completed_executions: number;
  failed_executions: number;
  cancelled_executions: number;
  success_rate_pct: number;
  avg_execution_ms: number;
  ai_total_tokens: number;
  ai_total_cost_usd: string;
  data_avg_quality_score: number;
}

export interface AnalyticsDailyPoint {
  date: string;
  total: number;
  completed: number;
  failed: number;
  avg_duration_ms: number;
}

export interface NodePerformanceRow {
  node_type: string;
  runs: number;
  failed: number;
  avg_duration_ms: number;
  max_duration_ms: number;
}

export interface TopWorkflowRow {
  workflow_name: string;
  runs: number;
  completed: number;
  failed: number;
  avg_duration_ms: number;
}

export interface AnalyticsReportResponse {
  period_days: number;
  kpis: AnalyticsReportKpis;
  daily_series: AnalyticsDailyPoint[];
  node_performance: NodePerformanceRow[];
  top_workflows: TopWorkflowRow[];
  quota_usage: {
    plan_tier: string;
    plan_display_name: string;
    executions_used: number;
    executions_limit: number;
    ai_tokens_used: number;
    ai_tokens_limit: number;
    active_members: number;
    members_limit: number;
    integrations_used: number;
    integrations_limit: number;
  };
}
