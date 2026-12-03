export type PlanTier = "starter" | "growth" | "enterprise";

export interface SubscriptionItem {
  id: string;
  plan_tier: PlanTier;
  plan_display_name: string;
  status: string;
  monthly_price_usd: string;
  executions_limit: number;
  members_limit: number;
  ai_tokens_limit: number;
  integrations_limit: number;
  billing_email: string;
  current_period_start: string;
  current_period_end: string;
  updated_at: string;
}

export interface BillingPlanCatalogItem {
  tier: PlanTier;
  display_name: string;
  monthly_price_usd: string;
  executions_limit: number;
  members_limit: number;
  ai_tokens_limit: number;
  integrations_limit: number;
  description: string;
}

export interface UsageRecordItem {
  id: string;
  metric_name: string;
  quantity: number;
  unit_cost_usd: string;
  period_label: string;
  metadata_json: Record<string, unknown>;
  created_at: string;
}

export interface BillingOverviewResponse {
  subscription: SubscriptionItem;
  usage: {
    executions_used: number;
    active_members: number;
    ai_tokens_used: number;
    ai_cost_usd: string;
    integrations_used: number;
  };
  plans: BillingPlanCatalogItem[];
  usage_records: UsageRecordItem[];
}
