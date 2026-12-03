import { apiRequest, setAccessToken } from "@/lib/apiClient";
import type {
  AuditChainVerificationReport,
  EgressRuleItem,
  KMSStatusResponse,
  MFADeviceItem,
  OrganizationAPIKeyItem,
  SIEMConfigItem,
  SSOProviderItem,
  TOTPEnrollResponse,
} from "@/types/security";

export function fetchMFADevices(): Promise<{
  devices: MFADeviceItem[];
  remaining_recovery_codes: number;
}> {
  return apiRequest("/auth/mfa/devices/");
}

export function enrollTOTPDevice(name: string): Promise<TOTPEnrollResponse> {
  return apiRequest("/auth/mfa/totp/enroll/", {
    method: "POST",
    body: JSON.stringify({ name }),
  });
}

export function confirmTOTPDevice(
  deviceId: string,
  code: string,
): Promise<{ device: MFADeviceItem; recovery_codes: string[] }> {
  return apiRequest("/auth/mfa/totp/confirm/", {
    method: "POST",
    body: JSON.stringify({ device_id: deviceId, code }),
  });
}

export function deleteMFADevice(deviceId: string): Promise<void> {
  return apiRequest(`/auth/mfa/devices/${deviceId}/`, { method: "DELETE" });
}

export async function performStepUpAuth(payload: {
  code?: string;
  recovery_code?: string;
}): Promise<{ access_token: string; mfa_verified_at: number }> {
  const data = await apiRequest<{ access_token: string; mfa_verified_at: number }>(
    "/auth/mfa/step-up/",
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
  setAccessToken(data.access_token);
  return data;
}

export function fetchSSOProviders(orgId: string): Promise<{ providers: SSOProviderItem[] }> {
  return apiRequest(`/organizations/${orgId}/security/sso/`);
}

export function createSSOProvider(
  orgId: string,
  payload: {
    name: string;
    issuer_url: string;
    client_id: string;
    client_secret?: string;
    allowed_domains: string[];
    default_role: string;
    jit_provisioning: boolean;
  },
): Promise<{ provider: SSOProviderItem }> {
  return apiRequest(`/organizations/${orgId}/security/sso/`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function deleteSSOProvider(orgId: string, providerId: string): Promise<void> {
  return apiRequest(`/organizations/${orgId}/security/sso/${providerId}/`, { method: "DELETE" });
}

export function fetchAPIKeys(
  orgId: string,
): Promise<{ api_keys: OrganizationAPIKeyItem[]; available_scopes: string[] }> {
  return apiRequest(`/organizations/${orgId}/security/api-keys/`);
}

export function createAPIKey(
  orgId: string,
  payload: { name: string; scopes: string[]; allowed_workflow_ids?: string[] },
): Promise<{ api_key: OrganizationAPIKeyItem; raw_key: string }> {
  return apiRequest(`/organizations/${orgId}/security/api-keys/`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function revokeAPIKey(orgId: string, keyId: string): Promise<void> {
  return apiRequest(`/organizations/${orgId}/security/api-keys/${keyId}/`, { method: "DELETE" });
}

export function fetchEgressRules(
  orgId: string,
): Promise<{ egress_allowlist_enabled: boolean; rules: EgressRuleItem[] }> {
  return apiRequest(`/organizations/${orgId}/security/egress/`);
}

export function updateEgressPolicy(
  orgId: string,
  egress_allowlist_enabled: boolean,
): Promise<{ egress_allowlist_enabled: boolean }> {
  return apiRequest(`/organizations/${orgId}/security/egress/policy/`, {
    method: "PATCH",
    body: JSON.stringify({ egress_allowlist_enabled }),
  });
}

export function createEgressRule(
  orgId: string,
  payload: { domain_pattern: string; allowed_ports: number[]; description?: string },
): Promise<{ rule: EgressRuleItem }> {
  return apiRequest(`/organizations/${orgId}/security/egress/`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function deleteEgressRule(orgId: string, ruleId: string): Promise<void> {
  return apiRequest(`/organizations/${orgId}/security/egress/${ruleId}/`, { method: "DELETE" });
}

export function fetchKMSStatus(orgId: string): Promise<KMSStatusResponse> {
  return apiRequest(`/organizations/${orgId}/security/kms/`);
}

export function rotateOrganizationDEK(orgId: string): Promise<{ envelope: unknown }> {
  return apiRequest(`/organizations/${orgId}/security/kms/rotate/`, { method: "POST" });
}

export function verifyAuditChain(
  orgId: string,
): Promise<{ verification: AuditChainVerificationReport }> {
  return apiRequest(`/organizations/${orgId}/audit/verify/`);
}

export function fetchSIEMConfigs(orgId: string): Promise<{ siem_configs: SIEMConfigItem[] }> {
  return apiRequest(`/organizations/${orgId}/security/siem/`);
}

export function createSIEMConfig(
  orgId: string,
  payload: {
    name: string;
    endpoint_url: string;
    signing_secret: string;
    siem_format: "json" | "splunk_hec" | "datadog";
  },
): Promise<{ siem_config: SIEMConfigItem }> {
  return apiRequest(`/organizations/${orgId}/security/siem/`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function deleteSIEMConfig(orgId: string, configId: string): Promise<void> {
  return apiRequest(`/organizations/${orgId}/security/siem/${configId}/`, { method: "DELETE" });
}
