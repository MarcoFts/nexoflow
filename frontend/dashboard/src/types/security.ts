/**
 * Tipos de dominio para Security Hub (MFA, SSO OIDC, API Keys, Egress Firewall, KMS y SIEM).
 */

export interface MFADeviceItem {
  id: string;
  name: string;
  device_type: "totp" | "webauthn";
  is_verified: boolean;
  last_used_at: string | null;
  created_at: string;
}

export interface TOTPEnrollResponse {
  device_id: string;
  name: string;
  secret: string;
  otpauth_uri: string;
}

export interface SSOProviderItem {
  id: string;
  name: string;
  issuer_url: string;
  client_id: string;
  allowed_domains: string[];
  group_role_mapping_json?: Record<string, string>;
  default_role: string;
  jit_provisioning: boolean;
  enforce_sso: boolean;
  is_active: boolean;
  created_at?: string;
}

export interface OrganizationAPIKeyItem {
  id: string;
  name: string;
  key_prefix: string;
  scopes: string[];
  allowed_workflow_ids: string[];
  expires_at: string | null;
  last_used_at: string | null;
  revoked_at: string | null;
  created_at: string;
}

export interface EgressRuleItem {
  id: string;
  domain_pattern: string;
  allowed_ports: number[];
  description: string;
  is_active: boolean;
  created_at?: string;
}

export interface KeyEnvelopeItem {
  id: string;
  key_version: number;
  kms_provider: string;
  kek_key_id: string;
  status: "active" | "rotated" | "revoked";
  rotated_at: string | null;
  revoked_at: string | null;
  created_at: string;
}

export interface KMSStatusResponse {
  active_provider: string;
  active_kek_key_id: string;
  envelopes: KeyEnvelopeItem[];
}

export interface AuditChainVerificationReport {
  is_valid: boolean;
  total_entries: number;
  verified_entries: number;
  first_broken_id: string | null;
  reason: string;
  last_hash: string;
}

export interface SIEMConfigItem {
  id: string;
  name: string;
  endpoint_url: string;
  siem_format: "json" | "splunk_hec" | "datadog";
  is_active: boolean;
  last_exported_at: string | null;
  last_error: string;
  created_at: string;
}
