import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import * as AuthContextModule from "@/app/AuthContext";
import { AnalyticsPage } from "@/features/analytics/AnalyticsPage";
import { BillingPage } from "@/features/billing/BillingPage";
import * as analyticsService from "@/services/analyticsService";
import * as billingService from "@/services/billingService";

function mockAdminAuth() {
  vi.spyOn(AuthContextModule, "useAuth").mockReturnValue({
    status: "authenticated",
    user: {
      id: "u1",
      email: "owner@acme.com",
      full_name: "Owner",
      is_platform_admin: false,
      is_email_verified: true,
      created_at: "2026-12-03T00:00:00Z",
    },
    organizations: [{ organization_id: "org-1", name: "Acme", slug: "acme", role: "owner" }],
    activeOrgId: "org-1",
    activeOrganization: {
      organization_id: "org-1",
      name: "Acme",
      slug: "acme",
      role: "owner",
    },
    setActiveOrgId: vi.fn(),
    login: vi.fn(),
    logout: vi.fn(),
    refreshProfile: vi.fn(),
  });
}

describe("AnalyticsPage y BillingPage", () => {
  it("renderiza KPIs, tendencias diarias y rendimiento por nodo en AnalyticsPage", async () => {
    mockAdminAuth();
    vi.spyOn(analyticsService, "fetchAnalyticsReport").mockResolvedValue({
      period_days: 30,
      kpis: {
        total_executions: 15,
        completed_executions: 14,
        failed_executions: 1,
        cancelled_executions: 0,
        success_rate_pct: 93.33,
        avg_execution_ms: 210,
        ai_total_tokens: 1800,
        ai_total_cost_usd: "0.000540",
        data_avg_quality_score: 98.5,
      },
      daily_series: [
        { date: "2026-12-03", total: 15, completed: 14, failed: 1, avg_duration_ms: 210 },
      ],
      node_performance: [
        {
          node_type: "http_request",
          runs: 15,
          failed: 1,
          avg_duration_ms: 140,
          max_duration_ms: 320,
        },
      ],
      top_workflows: [
        {
          workflow_name: "Facturación Auto",
          runs: 15,
          completed: 14,
          failed: 1,
          avg_duration_ms: 210,
        },
      ],
      quota_usage: {
        plan_tier: "starter",
        plan_display_name: "Starter",
        executions_used: 15,
        executions_limit: 1000,
        ai_tokens_used: 1800,
        ai_tokens_limit: 500000,
        active_members: 3,
        members_limit: 25,
        integrations_used: 2,
        integrations_limit: 10,
      },
    });

    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={queryClient}>
        <AnalyticsPage />
      </QueryClientProvider>,
    );

    await waitFor(() => {
      expect(screen.getByText("93.33%")).toBeInTheDocument();
      expect(screen.getByText("Facturación Auto")).toBeInTheDocument();
      expect(screen.getByText("http_request")).toBeInTheDocument();
    });
  });

  it("permite cambiar de plan SaaS en BillingPage", async () => {
    mockAdminAuth();
    vi.spyOn(billingService, "fetchBillingOverview").mockResolvedValue({
      subscription: {
        id: "sub-1",
        plan_tier: "starter",
        plan_display_name: "Starter",
        status: "active",
        monthly_price_usd: "0.00",
        executions_limit: 1000,
        members_limit: 25,
        ai_tokens_limit: 500000,
        integrations_limit: 10,
        billing_email: "",
        current_period_start: "2026-12-01T00:00:00Z",
        current_period_end: "2026-12-31T00:00:00Z",
        updated_at: "2026-12-03T00:00:00Z",
      },
      usage: {
        executions_used: 15,
        active_members: 3,
        ai_tokens_used: 1800,
        ai_cost_usd: "0.000540",
        integrations_used: 2,
      },
      plans: [
        {
          tier: "starter",
          display_name: "Starter",
          monthly_price_usd: "0.00",
          executions_limit: 1000,
          members_limit: 25,
          ai_tokens_limit: 500000,
          integrations_limit: 10,
          description: "Plan base",
        },
        {
          tier: "growth",
          display_name: "Growth",
          monthly_price_usd: "79.00",
          executions_limit: 25000,
          members_limit: 100,
          ai_tokens_limit: 5000000,
          integrations_limit: 50,
          description: "Plan Growth",
        },
      ],
      usage_records: [],
    });

    const changeSpy = vi.spyOn(billingService, "changeSubscriptionPlan").mockResolvedValue({
      subscription: {
        id: "sub-1",
        plan_tier: "growth",
        plan_display_name: "Growth",
        status: "active",
        monthly_price_usd: "79.00",
        executions_limit: 25000,
        members_limit: 100,
        ai_tokens_limit: 5000000,
        integrations_limit: 50,
        billing_email: "",
        current_period_start: "2026-12-01T00:00:00Z",
        current_period_end: "2026-12-31T00:00:00Z",
        updated_at: "2026-12-03T00:05:00Z",
      },
    });

    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={queryClient}>
        <BillingPage />
      </QueryClientProvider>,
    );

    await waitFor(() => {
      expect(screen.getByText(/Plan actual: Starter/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Cambiar a Growth/i }));
    await waitFor(() => {
      expect(changeSpy).toHaveBeenCalledWith("org-1", {
        plan_tier: "growth",
        billing_email: undefined,
      });
      expect(screen.getByText(/Plan actualizado a Growth/i)).toBeInTheDocument();
    });
  });
});
