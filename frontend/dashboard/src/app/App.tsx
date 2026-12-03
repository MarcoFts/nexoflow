import { Suspense, lazy, useState, type ReactNode } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { X } from "lucide-react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router";
import { AuthProvider, useAuth } from "@/app/AuthContext";
import { LoadingSkeleton } from "@/components/FeedbackStates";
import { ForgotPasswordPage } from "@/features/auth/ForgotPasswordPage";
import { SignedApprovalConfirmPage } from "@/features/approvals/SignedApprovalConfirmPage";
import { LoginPage } from "@/features/auth/LoginPage";
import { CreateOrganizationForm } from "@/features/auth/OnboardingOrganizationPage";
import { RegisterPage } from "@/features/auth/RegisterPage";
import { DashboardPage } from "@/features/dashboard/DashboardPage";
import { AppShell } from "@/layouts/AppShell";

const WorkflowsListPage = lazy(() =>
  import("@/features/workflows/WorkflowsListPage").then((m) => ({ default: m.WorkflowsListPage })),
);
const FlowBuilderPage = lazy(() =>
  import("@/features/workflows/FlowBuilderPage").then((m) => ({ default: m.FlowBuilderPage })),
);
const ExecutionsPage = lazy(() =>
  import("@/features/executions/ExecutionsPage").then((m) => ({ default: m.ExecutionsPage })),
);
const IntegrationsPage = lazy(() =>
  import("@/features/integrations/IntegrationsPage").then((m) => ({ default: m.IntegrationsPage })),
);
const IntelligencePage = lazy(() =>
  import("@/features/intelligence/IntelligencePage").then((m) => ({ default: m.IntelligencePage })),
);
const DataEnginePage = lazy(() =>
  import("@/features/data-engine/DataEnginePage").then((m) => ({ default: m.DataEnginePage })),
);
const AnalyticsPage = lazy(() =>
  import("@/features/analytics/AnalyticsPage").then((m) => ({ default: m.AnalyticsPage })),
);
const BillingPage = lazy(() =>
  import("@/features/billing/BillingPage").then((m) => ({ default: m.BillingPage })),
);
const TeamPage = lazy(() =>
  import("@/features/team/TeamPage").then((m) => ({ default: m.TeamPage })),
);
const SettingsPage = lazy(() =>
  import("@/features/settings/SettingsPage").then((m) => ({ default: m.SettingsPage })),
);

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 15_000,
      refetchOnWindowFocus: false,
    },
  },
});

function ProtectedLayout({ children }: { children: ReactNode }) {
  const { status } = useAuth();
  const [createOrgOpen, setCreateOrgOpen] = useState(false);

  if (status === "loading") {
    return (
      <div className="mx-auto max-w-4xl px-6 py-16">
        <LoadingSkeleton label="Restaurando sesión segura..." />
      </div>
    );
  }

  if (status === "unauthenticated") {
    return <Navigate to="/login" replace />;
  }

  return (
    <AppShell onCreateOrganization={() => setCreateOrgOpen(true)}>
      <Suspense fallback={<LoadingSkeleton label="Cargando módulo..." />}>{children}</Suspense>
      {createOrgOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4 backdrop-blur-xs">
          <div className="w-full max-w-md rounded-xl border border-slate-800 bg-slate-900 p-6 shadow-xl">
            <div className="mb-4 flex items-center justify-between">
              <h2 className="text-base font-semibold text-white">Nueva organización</h2>
              <button
                type="button"
                aria-label="Cerrar modal"
                onClick={() => setCreateOrgOpen(false)}
                className="rounded-md p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <CreateOrganizationForm onSuccess={() => setCreateOrgOpen(false)} />
          </div>
        </div>
      )}
    </AppShell>
  );
}

function PublicOnlyRoute({ children }: { children: ReactNode }) {
  const { status } = useAuth();
  if (status === "authenticated") {
    return <Navigate to="/" replace />;
  }
  return <>{children}</>;
}

/**
 * Enrutador raíz de la plataforma NexoFlow con code-splitting por módulo.
 */
export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route
              path="/login"
              element={
                <PublicOnlyRoute>
                  <LoginPage />
                </PublicOnlyRoute>
              }
            />
            <Route
              path="/register"
              element={
                <PublicOnlyRoute>
                  <RegisterPage />
                </PublicOnlyRoute>
              }
            />
            <Route
              path="/forgot-password"
              element={
                <PublicOnlyRoute>
                  <ForgotPasswordPage />
                </PublicOnlyRoute>
              }
            />
            <Route path="/approvals/confirm" element={<SignedApprovalConfirmPage />} />

            <Route
              path="/"
              element={
                <ProtectedLayout>
                  <DashboardPage />
                </ProtectedLayout>
              }
            />
            <Route
              path="/workflows"
              element={
                <ProtectedLayout>
                  <WorkflowsListPage />
                </ProtectedLayout>
              }
            />
            <Route
              path="/workflows/:workflowId"
              element={
                <ProtectedLayout>
                  <FlowBuilderPage />
                </ProtectedLayout>
              }
            />
            <Route
              path="/executions"
              element={
                <ProtectedLayout>
                  <ExecutionsPage />
                </ProtectedLayout>
              }
            />
            <Route
              path="/integrations"
              element={
                <ProtectedLayout>
                  <IntegrationsPage />
                </ProtectedLayout>
              }
            />
            <Route
              path="/intelligence"
              element={
                <ProtectedLayout>
                  <IntelligencePage />
                </ProtectedLayout>
              }
            />
            <Route
              path="/data-engine"
              element={
                <ProtectedLayout>
                  <DataEnginePage />
                </ProtectedLayout>
              }
            />
            <Route
              path="/analytics"
              element={
                <ProtectedLayout>
                  <AnalyticsPage />
                </ProtectedLayout>
              }
            />
            <Route
              path="/team"
              element={
                <ProtectedLayout>
                  <TeamPage />
                </ProtectedLayout>
              }
            />
            <Route
              path="/settings"
              element={
                <ProtectedLayout>
                  <SettingsPage />
                </ProtectedLayout>
              }
            />
            <Route
              path="/billing"
              element={
                <ProtectedLayout>
                  <BillingPage />
                </ProtectedLayout>
              }
            />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}
