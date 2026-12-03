import { apiRequest } from "@/lib/apiClient";
import type {
  CreateIntegrationPayload,
  IntegrationItem,
  IntegrationType,
  WebhookDeliveryItem,
  WebhookEndpointItem,
} from "@/types/integration";

/**
 * Lista conectores configurados en la organización con filtro opcional por tipo.
 */
export function fetchIntegrations(
  orgId: string,
  integrationType?: IntegrationType | "all",
): Promise<{ integrations: IntegrationItem[] }> {
  const query =
    integrationType && integrationType !== "all"
      ? `?integration_type=${encodeURIComponent(integrationType)}`
      : "";
  return apiRequest<{ integrations: IntegrationItem[] }>(
    `/organizations/${orgId}/integrations/${query}`,
  );
}

/**
 * Crea una nueva integración cifrando secretos en el backend.
 */
export function createIntegration(
  orgId: string,
  payload: CreateIntegrationPayload,
): Promise<{ integration: IntegrationItem }> {
  return apiRequest<{ integration: IntegrationItem }>(`/organizations/${orgId}/integrations/`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

/**
 * Elimina un conector de la organización.
 */
export function deleteIntegration(orgId: string, integrationId: string): Promise<void> {
  return apiRequest<void>(`/organizations/${orgId}/integrations/${integrationId}/`, {
    method: "DELETE",
  });
}

/**
 * Ejecuta una prueba de conectividad y validación SSRF del conector.
 */
export function testIntegration(
  orgId: string,
  integrationId: string,
): Promise<{
  result: { ok: boolean; message: string; status_code: number | null };
  integration: IntegrationItem;
}> {
  return apiRequest<{
    result: { ok: boolean; message: string; status_code: number | null };
    integration: IntegrationItem;
  }>(`/organizations/${orgId}/integrations/${integrationId}/test/`, {
    method: "POST",
    body: JSON.stringify({}),
  });
}

/**
 * Recifra los secretos del conector con la clave activa del keyring.
 */
export function rotateIntegrationSecrets(
  orgId: string,
  integrationId: string,
): Promise<{ integration: IntegrationItem }> {
  return apiRequest<{ integration: IntegrationItem }>(
    `/organizations/${orgId}/integrations/${integrationId}/rotate-secrets/`,
    {
      method: "POST",
      body: JSON.stringify({}),
    },
  );
}

/**
 * Lista endpoints webhook entrantes firmados con HMAC-SHA256.
 */
export function fetchWebhookEndpoints(
  orgId: string,
): Promise<{ webhook_endpoints: WebhookEndpointItem[] }> {
  return apiRequest<{ webhook_endpoints: WebhookEndpointItem[] }>(
    `/organizations/${orgId}/integrations/webhooks/`,
  );
}

/**
 * Crea un endpoint webhook entrante y recibe su secreto HMAC por única vez.
 */
export function createWebhookEndpoint(
  orgId: string,
  payload: { name: string; workflow_id: string; replay_window_seconds?: number },
): Promise<{ webhook_endpoint: WebhookEndpointItem; signing_secret: string }> {
  return apiRequest<{ webhook_endpoint: WebhookEndpointItem; signing_secret: string }>(
    `/organizations/${orgId}/integrations/webhooks/`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

/**
 * Rota el secreto HMAC-SHA256 de un endpoint webhook entrante.
 */
export function rotateWebhookEndpointSecret(
  orgId: string,
  endpointId: string,
): Promise<{ webhook_endpoint: WebhookEndpointItem; signing_secret: string }> {
  return apiRequest<{ webhook_endpoint: WebhookEndpointItem; signing_secret: string }>(
    `/organizations/${orgId}/integrations/webhooks/${endpointId}/rotate-secret/`,
    {
      method: "POST",
      body: JSON.stringify({}),
    },
  );
}

/**
 * Elimina un endpoint webhook entrante.
 */
export function deleteWebhookEndpoint(orgId: string, endpointId: string): Promise<void> {
  return apiRequest<void>(`/organizations/${orgId}/integrations/webhooks/${endpointId}/`, {
    method: "DELETE",
  });
}

/**
 * Lista el historial reciente de entregas webhook entrantes y salientes.
 */
export function fetchWebhookDeliveries(
  orgId: string,
): Promise<{ deliveries: WebhookDeliveryItem[] }> {
  return apiRequest<{ deliveries: WebhookDeliveryItem[] }>(
    `/organizations/${orgId}/integrations/webhooks/deliveries/`,
  );
}
