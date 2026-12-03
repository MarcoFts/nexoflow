import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { KeyRound, Plug, Play, Plus, RefreshCw, ShieldCheck, Trash2, Webhook } from "lucide-react";
import { useAuth } from "@/app/AuthContext";
import { Button } from "@/components/Button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/Card";
import { EmptyState, ErrorAlert, LoadingSkeleton, PageHeader } from "@/components/FeedbackStates";
import { Input } from "@/components/Input";
import { StatusBadge } from "@/components/StatusBadge";
import { OnboardingOrganizationPage } from "@/features/auth/OnboardingOrganizationPage";
import { ApiError } from "@/lib/apiClient";
import {
  createIntegration,
  createWebhookEndpoint,
  deleteIntegration,
  deleteWebhookEndpoint,
  fetchIntegrations,
  fetchWebhookDeliveries,
  fetchWebhookEndpoints,
  rotateIntegrationSecrets,
  rotateWebhookEndpointSecret,
  testIntegration,
} from "@/services/integrationService";
import { fetchWorkflows } from "@/services/workflowService";
import type { IntegrationStatus, IntegrationType } from "@/types/integration";

const TYPE_FILTERS: { value: IntegrationType | "all"; label: string }[] = [
  { value: "all", label: "Todos" },
  { value: "rest_api", label: "REST API" },
  { value: "webhook_outbound", label: "Webhook saliente" },
  { value: "smtp_email", label: "Correo SMTP" },
  { value: "webhook_inbound", label: "Webhook entrante" },
];

function mapIntegrationStatus(status: IntegrationStatus): "ok" | "degraded" | "error" {
  if (status === "active") return "ok";
  if (status === "error") return "error";
  return "degraded";
}

/**
 * Integrations Hub: conectores cifrados AES-256-GCM, webhooks HMAC y entregas.
 */
export function IntegrationsPage() {
  const { activeOrgId } = useAuth();
  const queryClient = useQueryClient();

  const [typeFilter, setTypeFilter] = useState<IntegrationType | "all">("all");
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionSuccess, setActionSuccess] = useState<string | null>(null);

  // Formulario de alta de conector
  const [name, setName] = useState("");
  const [integrationType, setIntegrationType] = useState<IntegrationType>("rest_api");
  const [endpointUrl, setEndpointUrl] = useState("");
  const [fromEmail, setFromEmail] = useState("");
  const [secretKeyName, setSecretKeyName] = useState("bearer_token");
  const [secretValue, setSecretValue] = useState("");

  // Formulario de webhook entrante
  const [webhookName, setWebhookName] = useState("");
  const [selectedWorkflowId, setSelectedWorkflowId] = useState("");
  const [revealedSecretBanner, setRevealedSecretBanner] = useState<{
    name: string;
    ingestUrl: string;
    signingSecret: string;
  } | null>(null);

  const integrationsQuery = useQuery({
    queryKey: ["organizations", activeOrgId, "integrations", typeFilter],
    queryFn: () => fetchIntegrations(activeOrgId!, typeFilter),
    enabled: Boolean(activeOrgId),
  });

  const webhooksQuery = useQuery({
    queryKey: ["organizations", activeOrgId, "webhooks"],
    queryFn: () => fetchWebhookEndpoints(activeOrgId!),
    enabled: Boolean(activeOrgId),
  });

  const deliveriesQuery = useQuery({
    queryKey: ["organizations", activeOrgId, "webhook-deliveries"],
    queryFn: () => fetchWebhookDeliveries(activeOrgId!),
    enabled: Boolean(activeOrgId),
  });

  const workflowsQuery = useQuery({
    queryKey: ["organizations", activeOrgId, "workflows"],
    queryFn: () => fetchWorkflows(activeOrgId!),
    enabled: Boolean(activeOrgId),
  });

  const refreshAll = async () => {
    await queryClient.invalidateQueries({ queryKey: ["organizations", activeOrgId] });
  };

  const createIntegrationMutation = useMutation({
    mutationFn: () => {
      const configJson: Record<string, unknown> = {};
      if (integrationType === "rest_api" && endpointUrl.trim()) {
        configJson.base_url = endpointUrl.trim();
      } else if (integrationType === "webhook_outbound" && endpointUrl.trim()) {
        configJson.target_url = endpointUrl.trim();
      } else if (integrationType === "smtp_email" && fromEmail.trim()) {
        configJson.from_email = fromEmail.trim();
      }

      const secrets: Record<string, string> = {};
      if (secretKeyName.trim() && secretValue.trim()) {
        secrets[secretKeyName.trim()] = secretValue.trim();
      }

      return createIntegration(activeOrgId!, {
        name: name.trim(),
        integration_type: integrationType,
        config_json: configJson,
        secrets,
      });
    },
    onSuccess: async () => {
      setActionError(null);
      setActionSuccess("Conector creado y secretos cifrados con AES-256-GCM.");
      setName("");
      setEndpointUrl("");
      setFromEmail("");
      setSecretValue("");
      await refreshAll();
    },
    onError: (err) => {
      setActionSuccess(null);
      setActionError(err instanceof ApiError ? err.message : "No se pudo crear la integración.");
    },
  });

  const testMutation = useMutation({
    mutationFn: (integrationId: string) => testIntegration(activeOrgId!, integrationId),
    onSuccess: async (data) => {
      setActionError(null);
      setActionSuccess(`Prueba finalizada: ${data.result.message}`);
      await refreshAll();
    },
    onError: (err) => {
      setActionSuccess(null);
      setActionError(err instanceof ApiError ? err.message : "Error al probar la integración.");
    },
  });

  const rotateMutation = useMutation({
    mutationFn: (integrationId: string) => rotateIntegrationSecrets(activeOrgId!, integrationId),
    onSuccess: async (data) => {
      setActionError(null);
      setActionSuccess(
        `Secretos recifrados con clave activa ${data.integration.secret_key_version || "v1"}.`,
      );
      await refreshAll();
    },
    onError: (err) => {
      setActionSuccess(null);
      setActionError(err instanceof ApiError ? err.message : "No se pudieron rotar los secretos.");
    },
  });

  const deleteIntegrationMutation = useMutation({
    mutationFn: (integrationId: string) => deleteIntegration(activeOrgId!, integrationId),
    onSuccess: async () => {
      setActionError(null);
      setActionSuccess("Integración eliminada.");
      await refreshAll();
    },
    onError: (err) => {
      setActionSuccess(null);
      setActionError(err instanceof ApiError ? err.message : "No se pudo eliminar la integración.");
    },
  });

  const createWebhookMutation = useMutation({
    mutationFn: (workflowId: string) =>
      createWebhookEndpoint(activeOrgId!, {
        name: webhookName.trim(),
        workflow_id: workflowId,
      }),
    onSuccess: async (data) => {
      setActionError(null);
      setWebhookName("");
      setRevealedSecretBanner({
        name: data.webhook_endpoint.name,
        ingestUrl: data.webhook_endpoint.ingest_url,
        signingSecret: data.signing_secret,
      });
      await refreshAll();
    },
    onError: (err) => {
      setActionError(err instanceof ApiError ? err.message : "No se pudo crear el webhook.");
    },
  });

  const rotateWebhookMutation = useMutation({
    mutationFn: (endpointId: string) => rotateWebhookEndpointSecret(activeOrgId!, endpointId),
    onSuccess: async (data) => {
      setActionError(null);
      setRevealedSecretBanner({
        name: data.webhook_endpoint.name,
        ingestUrl: data.webhook_endpoint.ingest_url,
        signingSecret: data.signing_secret,
      });
      await refreshAll();
    },
    onError: (err) => {
      setActionError(err instanceof ApiError ? err.message : "No se pudo rotar el secreto HMAC.");
    },
  });

  const deleteWebhookMutation = useMutation({
    mutationFn: (endpointId: string) => deleteWebhookEndpoint(activeOrgId!, endpointId),
    onSuccess: async () => {
      setActionError(null);
      await refreshAll();
    },
    onError: (err) => {
      setActionError(err instanceof ApiError ? err.message : "No se pudo eliminar el webhook.");
    },
  });

  if (!activeOrgId) {
    return <OnboardingOrganizationPage />;
  }

  const integrations = integrationsQuery.data?.integrations ?? [];
  const webhooks = webhooksQuery.data?.webhook_endpoints ?? [];
  const deliveries = deliveriesQuery.data?.deliveries ?? [];
  const workflows = workflowsQuery.data?.workflows ?? [];
  const effectiveWorkflowId = selectedWorkflowId || workflows[0]?.id || "";

  const handleCreateIntegration = (e: FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    createIntegrationMutation.mutate();
  };

  const handleCreateWebhook = (e: FormEvent) => {
    e.preventDefault();
    if (!webhookName.trim() || !effectiveWorkflowId) return;
    createWebhookMutation.mutate(effectiveWorkflowId);
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Integrations"
        description="Conectores externos cifrados con AES-256-GCM, protección SSRF y webhooks firmados HMAC-SHA256."
        actions={
          <Button
            variant="secondary"
            onClick={() => void refreshAll()}
            loading={integrationsQuery.isFetching || webhooksQuery.isFetching}
          >
            <RefreshCw className="h-4 w-4" aria-hidden="true" />
            Actualizar
          </Button>
        }
      />

      {actionError && <ErrorAlert title="Operación rechazada" message={actionError} />}

      {actionSuccess && (
        <div
          role="status"
          className="flex items-center gap-2 rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-4 py-3 text-xs text-emerald-200"
        >
          <ShieldCheck className="h-4 w-4 shrink-0 text-emerald-400" aria-hidden="true" />
          <span>{actionSuccess}</span>
        </div>
      )}

      {revealedSecretBanner && (
        <div
          role="alert"
          className="space-y-2 rounded-xl border border-amber-500/40 bg-amber-500/10 p-4 text-xs text-amber-100"
        >
          <div className="flex items-center justify-between gap-2">
            <strong className="text-amber-200">
              Secreto HMAC generado para "{revealedSecretBanner.name}" (se muestra una sola vez)
            </strong>
            <button
              type="button"
              onClick={() => setRevealedSecretBanner(null)}
              className="text-amber-300 underline hover:text-white"
            >
              Ocultar
            </button>
          </div>
          <p className="font-mono break-all text-amber-200">
            Ingest URL: {revealedSecretBanner.ingestUrl}
          </p>
          <p className="font-mono break-all text-white">
            Signing Secret: {revealedSecretBanner.signingSecret}
          </p>
        </div>
      )}

      {/* Alta de nuevo conector */}
      <Card>
        <CardHeader>
          <CardTitle>Nuevo conector seguro</CardTitle>
          <CardDescription>
            Las credenciales se cifran por organización con AES-256-GCM y nunca vuelven a exponerse.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleCreateIntegration} className="grid gap-4 md:grid-cols-2">
            <Input
              label="Nombre del conector"
              placeholder="Ej. CRM Corporativo"
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
            />
            <div className="space-y-1.5">
              <label
                htmlFor="integration-type-select"
                className="block text-xs font-medium text-slate-300"
              >
                Tipo de conector
              </label>
              <select
                id="integration-type-select"
                value={integrationType}
                onChange={(e) => setIntegrationType(e.target.value as IntegrationType)}
                className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white focus:border-indigo-500 focus:outline-none"
              >
                <option value="rest_api">REST API (HTTPS)</option>
                <option value="webhook_outbound">Webhook saliente (HMAC)</option>
                <option value="smtp_email">Correo SMTP</option>
                <option value="webhook_inbound">Webhook entrante</option>
              </select>
            </div>

            {(integrationType === "rest_api" || integrationType === "webhook_outbound") && (
              <Input
                label={integrationType === "rest_api" ? "Base URL (HTTPS)" : "Target URL (HTTPS)"}
                placeholder="https://api.externa.com/v1"
                value={endpointUrl}
                onChange={(e) => setEndpointUrl(e.target.value)}
              />
            )}

            {integrationType === "smtp_email" && (
              <Input
                label="Remitente (From Email)"
                placeholder="notificaciones@empresa.com"
                value={fromEmail}
                onChange={(e) => setFromEmail(e.target.value)}
              />
            )}

            <Input
              label="Nombre del secreto"
              placeholder="bearer_token / api_key / signing_secret"
              value={secretKeyName}
              onChange={(e) => setSecretKeyName(e.target.value)}
            />
            <Input
              label="Valor secreto (write-only)"
              type="password"
              placeholder="••••••••••••"
              value={secretValue}
              onChange={(e) => setSecretValue(e.target.value)}
            />

            <div className="md:col-span-2">
              <Button type="submit" loading={createIntegrationMutation.isPending}>
                <Plus className="h-4 w-4" aria-hidden="true" />
                Crear conector
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {/* Filtros y lista de conectores */}
      <div className="space-y-3">
        <div
          className="flex flex-wrap gap-2"
          role="group"
          aria-label="Filtrar integraciones por tipo"
        >
          {TYPE_FILTERS.map((opt) => (
            <button
              key={opt.value}
              type="button"
              onClick={() => setTypeFilter(opt.value)}
              className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
                typeFilter === opt.value
                  ? "border-indigo-500/50 bg-indigo-500/15 text-indigo-200"
                  : "border-slate-800 bg-slate-900 text-slate-400 hover:border-slate-700 hover:text-slate-200"
              }`}
            >
              {opt.label}
            </button>
          ))}
        </div>

        {integrationsQuery.isLoading ? (
          <LoadingSkeleton label="Cargando conectores..." />
        ) : integrationsQuery.isError ? (
          <ErrorAlert
            message={
              integrationsQuery.error instanceof ApiError
                ? integrationsQuery.error.message
                : "No se pudieron cargar los conectores."
            }
            onRetry={() => void integrationsQuery.refetch()}
          />
        ) : integrations.length === 0 ? (
          <EmptyState
            icon={<Plug className="h-5 w-5" />}
            title="Sin conectores configurados"
            description="Crea tu primer conector REST, Webhook o Correo para utilizarlo en el Flow Builder."
          />
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {integrations.map((integ) => (
              <Card key={integ.id}>
                <CardHeader>
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <CardTitle>{integ.name}</CardTitle>
                      <CardDescription>
                        {integ.integration_type} · Clave cifrado:{" "}
                        {integ.secret_key_version || "sin secretos"}
                      </CardDescription>
                    </div>
                    <StatusBadge status={mapIntegrationStatus(integ.status)} label={integ.status} />
                  </div>
                </CardHeader>
                <CardContent className="space-y-3 text-xs text-slate-300">
                  <p>
                    Secretos almacenados:{" "}
                    {integ.secret_keys.length > 0 ? integ.secret_keys.join(", ") : "ninguno"}
                  </p>
                  {integ.last_test_message && (
                    <p className={integ.last_test_ok ? "text-emerald-300" : "text-rose-300"}>
                      Última prueba: {integ.last_test_message}
                    </p>
                  )}
                  <div className="flex flex-wrap gap-2">
                    <Button
                      variant="secondary"
                      onClick={() => testMutation.mutate(integ.id)}
                      loading={testMutation.isPending}
                    >
                      <Play className="h-3.5 w-3.5" aria-hidden="true" />
                      Probar
                    </Button>
                    <Button
                      variant="secondary"
                      onClick={() => rotateMutation.mutate(integ.id)}
                      loading={rotateMutation.isPending}
                    >
                      <KeyRound className="h-3.5 w-3.5" aria-hidden="true" />
                      Rotar cifrado
                    </Button>
                    <Button
                      variant="danger"
                      onClick={() => deleteIntegrationMutation.mutate(integ.id)}
                      loading={deleteIntegrationMutation.isPending}
                    >
                      <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                      Eliminar
                    </Button>
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>
        )}
      </div>

      {/* Webhooks Entrantes HMAC */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Webhook className="h-4 w-4 text-indigo-400" aria-hidden="true" />
            Webhooks entrantes (HMAC-SHA256)
          </CardTitle>
          <CardDescription>
            Dispara workflows desde sistemas externos validando firma HMAC y ventana anti-replay.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <form onSubmit={handleCreateWebhook} className="grid gap-3 md:grid-cols-3">
            <Input
              label="Nombre del webhook"
              placeholder="Ej. Pedido Shopify"
              value={webhookName}
              onChange={(e) => setWebhookName(e.target.value)}
              required
            />
            <div className="space-y-1.5">
              <label
                htmlFor="webhook-workflow-select"
                className="block text-xs font-medium text-slate-300"
              >
                Workflow destino
              </label>
              <select
                id="webhook-workflow-select"
                value={effectiveWorkflowId}
                onChange={(e) => setSelectedWorkflowId(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white focus:border-indigo-500 focus:outline-none"
              >
                {workflows.length === 0 ? (
                  <option value="">Sin workflows disponibles</option>
                ) : (
                  workflows.map((wf) => (
                    <option key={wf.id} value={wf.id}>
                      {wf.name}
                    </option>
                  ))
                )}
              </select>
            </div>
            <div className="flex items-end">
              <Button
                type="submit"
                disabled={!effectiveWorkflowId}
                loading={createWebhookMutation.isPending}
              >
                <Plus className="h-4 w-4" aria-hidden="true" />
                Generar endpoint HMAC
              </Button>
            </div>
          </form>

          {webhooks.length === 0 ? (
            <p className="text-xs text-slate-400">
              No hay endpoints webhook entrantes registrados todavía.
            </p>
          ) : (
            <ul className="divide-y divide-slate-800/80 rounded-lg border border-slate-800">
              {webhooks.map((wh) => (
                <li
                  key={wh.id}
                  className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-xs"
                >
                  <div className="space-y-1">
                    <p className="font-semibold text-white">
                      {wh.name} → <span className="text-indigo-300">{wh.workflow_name}</span>
                    </p>
                    <p className="font-mono text-[11px] text-slate-400">{wh.ingest_url}</p>
                  </div>
                  <div className="flex gap-2">
                    <Button
                      variant="secondary"
                      onClick={() => rotateWebhookMutation.mutate(wh.id)}
                      loading={rotateWebhookMutation.isPending}
                    >
                      <KeyRound className="h-3.5 w-3.5" aria-hidden="true" />
                      Rotar secreto
                    </Button>
                    <Button
                      variant="danger"
                      onClick={() => deleteWebhookMutation.mutate(wh.id)}
                      loading={deleteWebhookMutation.isPending}
                    >
                      <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                      Eliminar
                    </Button>
                  </div>
                </li>
              ))}
            </ul>
          )}

          {deliveries.length > 0 && (
            <div className="space-y-2 pt-2">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                Entregas recientes ({deliveries.length})
              </h3>
              <ul className="divide-y divide-slate-800/70 rounded-lg border border-slate-800 bg-slate-950/40">
                {deliveries.slice(0, 10).map((deliv) => (
                  <li
                    key={deliv.id}
                    className="flex items-center justify-between px-3 py-2 text-xs text-slate-300"
                  >
                    <span className="truncate font-mono">
                      [{deliv.direction}] {deliv.delivery_id}
                    </span>
                    <StatusBadge
                      status={deliv.succeeded ? "ok" : "error"}
                      label={String(deliv.status_code ?? (deliv.succeeded ? "OK" : "ERR"))}
                    />
                  </li>
                ))}
              </ul>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
