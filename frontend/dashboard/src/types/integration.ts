export type IntegrationType = "rest_api" | "webhook_inbound" | "webhook_outbound" | "smtp_email";

export type IntegrationStatus = "active" | "disabled" | "error";

export interface IntegrationItem {
  id: string;
  name: string;
  slug: string;
  integration_type: IntegrationType;
  status: IntegrationStatus;
  description: string;
  config_json: Record<string, unknown>;
  secret_keys: string[];
  secret_key_version: string;
  last_tested_at: string | null;
  last_test_ok: boolean | null;
  last_test_message: string;
  created_at: string;
  updated_at: string;
}

export interface CreateIntegrationPayload {
  name: string;
  integration_type: IntegrationType;
  description?: string;
  config_json?: Record<string, unknown>;
  secrets?: Record<string, string>;
}

export interface WebhookEndpointItem {
  id: string;
  name: string;
  workflow_id: string;
  workflow_name: string;
  public_token: string;
  ingest_url: string;
  is_active: boolean;
  replay_window_seconds: number;
  last_triggered_at: string | null;
  created_at: string;
}

export interface WebhookDeliveryItem {
  id: string;
  direction: "inbound" | "outbound";
  delivery_id: string;
  target_url: string;
  status_code: number | null;
  succeeded: boolean;
  error_message: string;
  request_metadata: Record<string, unknown>;
  created_at: string;
}
