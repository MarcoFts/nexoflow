import { useState, type ReactNode } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { X } from "lucide-react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router";
import { AuthProvider, useAuth } from "@/app/AuthContext";
import { LoadingSkeleton } from "@/components/FeedbackStates";
import { ForgotPasswordPage } from "@/features/auth/ForgotPasswordPage";
import { LoginPage } from "@/features/auth/LoginPage";
import { CreateOrganizationForm } from "@/features/auth/OnboardingOrganizationPage";
import { RegisterPage } from "@/features/auth/RegisterPage";
import { DashboardPage } from "@/features/dashboard/DashboardPage";
import { ModulePlaceholderPage } from "@/features/placeholders/ModulePlaceholderPage";
import { SettingsPage } from "@/features/settings/SettingsPage";
import { TeamPage } from "@/features/team/TeamPage";
import { AppShell } from "@/layouts/AppShell";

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
      {children}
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
 * Enrutador raíz de la plataforma NexoFlow.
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
                  <ModulePlaceholderPage
                    title="Workflows"
                    description="Editor visual Flow Builder con React Flow y versionado inmutable."
                    phaseLabel="Planificado para Fase 4"
                    capabilities={[
                      "Editor visual DAG con 10 tipos de nodos",
                      "Contratos I/O validados y versionado inmutable",
                    ]}
                  />
                </ProtectedLayout>
              }
            />
            <Route
              path="/executions"
              element={
                <ProtectedLayout>
                  <ModulePlaceholderPage
                    title="Executions"
                    description="Centro de ejecución, reintentos idempotentes y trazabilidad."
                    phaseLabel="Planificado para Fase 5"
                    capabilities={[
                      "Motor DAG asíncrono sobre Celery y Redis",
                      "Estados Pending, Running, Waiting Approval, Completed y Failed",
                    ]}
                  />
                </ProtectedLayout>
              }
            />
            <Route
              path="/integrations"
              element={
                <ProtectedLayout>
                  <ModulePlaceholderPage
                    title="Integrations"
                    description="Conectores REST, Webhooks, correo y credenciales cifradas."
                    phaseLabel="Planificado para Fase 6"
                    capabilities={[
                      "Protección SSRF y firma HMAC en webhooks",
                      "Cifrado AES-256-GCM con rotación de claves",
                    ]}
                  />
                </ProtectedLayout>
              }
            />
            <Route
              path="/intelligence"
              element={
                <ProtectedLayout>
                  <ModulePlaceholderPage
                    title="AI Intelligence"
                    description="Capa agnóstica de IA con validación Pydantic y control de costos."
                    phaseLabel="Planificado para Fase 7"
                    capabilities={[
                      "Clasificación, extracción y resúmenes estructurados",
                      "Prompts versionados y defensa contra prompt injection",
                    ]}
                  />
                </ProtectedLayout>
              }
            />
            <Route
              path="/data-engine"
              element={
                <ProtectedLayout>
                  <ModulePlaceholderPage
                    title="Data Engine"
                    description="Transformación declarativa, normalización y aprobaciones humanas."
                    phaseLabel="Planificado para Fase 8"
                    capabilities={[
                      "Validación de calidad y limpieza de datos",
                      "Pausa y reanudación segura con aprobaciones",
                    ]}
                  />
                </ProtectedLayout>
              }
            />
            <Route
              path="/analytics"
              element={
                <ProtectedLayout>
                  <ModulePlaceholderPage
                    title="Analytics"
                    description="Reportes avanzados, tiempos por nodo y consumo operativo."
                    phaseLabel="Planificado para Fase 9"
                    capabilities={[
                      "Tendencias históricas de ejecuciones",
                      "Desglose de costos y cuotas por organización",
                    ]}
                  />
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
                  <ModulePlaceholderPage
                    title="Billing"
                    description="Planes, límites de consumo y preparación comercial SaaS."
                    phaseLabel="Planificado para Fase 9"
                    capabilities={[
                      "Gestión de planes y cuotas por organización",
                      "Auditoría de consumo mensual",
                    ]}
                  />
                </ProtectedLayout>
              }
            />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}
