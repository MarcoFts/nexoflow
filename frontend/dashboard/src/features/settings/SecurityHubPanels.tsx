import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Copy, KeyRound, Lock, ShieldCheck, Trash2 } from "lucide-react";
import { QRCodeSVG } from "qrcode.react";
import { Button } from "@/components/Button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/Card";
import { ErrorAlert, LoadingSkeleton } from "@/components/FeedbackStates";
import { Input } from "@/components/Input";
import { StatusBadge } from "@/components/StatusBadge";
import { ApiError } from "@/lib/apiClient";
import {
  confirmTOTPDevice,
  createAPIKey,
  createEgressRule,
  createSIEMConfig,
  createSSOProvider,
  deleteEgressRule,
  deleteMFADevice,
  deleteSIEMConfig,
  deleteSSOProvider,
  enrollTOTPDevice,
  fetchAPIKeys,
  fetchEgressRules,
  fetchKMSStatus,
  fetchMFADevices,
  fetchSIEMConfigs,
  fetchSSOProviders,
  performStepUpAuth,
  revokeAPIKey,
  rotateOrganizationDEK,
  updateEgressPolicy,
  verifyAuditChain,
} from "@/services/securityService";
import type { TOTPEnrollResponse } from "@/types/security";

export function isStepUpError(err: unknown): boolean {
  if (!(err instanceof ApiError)) return false;
  if (err.status !== 403) return false;
  const payload = err.payload as { code?: string } | undefined;
  return payload?.code === "step_up_required";
}

export function StepUpModal({
  open,
  onClose,
  onVerified,
}: {
  open: boolean;
  onClose: () => void;
  onVerified: () => void;
}) {
  const [code, setCode] = useState("");
  const [useRecovery, setUseRecovery] = useState(false);
  const [errMsg, setErrMsg] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  if (!open) return null;

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!code.trim()) return;
    setErrMsg(null);
    setLoading(true);
    try {
      await performStepUpAuth(useRecovery ? { recovery_code: code.trim() } : { code: code.trim() });
      setCode("");
      onVerified();
      onClose();
    } catch (err) {
      setErrMsg(err instanceof ApiError ? err.message : "Código MFA inválido.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Verificación Step-Up Auth"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4"
    >
      <Card className="w-full max-w-md">
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Lock className="h-4 w-4 text-orange-400" aria-hidden="true" />
            Step-Up Auth requerido
          </CardTitle>
          <CardDescription>
            Esta acción crítica requiere confirmar tu segundo factor MFA (vigente por 5 minutos).
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
            {errMsg && <ErrorAlert message={errMsg} />}
            <Input
              label={useRecovery ? "Código de respaldo" : "Código TOTP (6 dígitos)"}
              placeholder={useRecovery ? "AB12-CD34" : "123456"}
              value={code}
              onChange={(e) => setCode(e.target.value)}
            />
            <button
              type="button"
              onClick={() => {
                setUseRecovery((v) => !v);
                setCode("");
              }}
              className="text-xs font-medium text-orange-400 hover:text-orange-300"
            >
              {useRecovery ? "Usar código TOTP" : "Usar código de respaldo"}
            </button>
            <div className="flex justify-end gap-2">
              <Button type="button" variant="secondary" onClick={onClose}>
                Cancelar
              </Button>
              <Button type="submit" loading={loading}>
                Confirmar identidad
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}

export function MFASecurityPanel() {
  const queryClient = useQueryClient();
  const [deviceName, setDeviceName] = useState("Authenticator");
  const [pendingEnroll, setPendingEnroll] = useState<TOTPEnrollResponse | null>(null);
  const [confirmCode, setConfirmCode] = useState("");
  const [copiedSecret, setCopiedSecret] = useState(false);
  const [recoveryCodes, setRecoveryCodes] = useState<string[] | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  async function handleCopySecret(secret: string) {
    try {
      await navigator.clipboard.writeText(secret);
      setCopiedSecret(true);
      window.setTimeout(() => setCopiedSecret(false), 2000);
    } catch {
      setCopiedSecret(false);
    }
  }

  const devicesQuery = useQuery({
    queryKey: ["auth", "mfa", "devices"],
    queryFn: fetchMFADevices,
  });

  const enrollMutation = useMutation({
    mutationFn: () => enrollTOTPDevice(deviceName),
    onSuccess: (res) => {
      setErrorMsg(null);
      setPendingEnroll(res);
    },
    onError: (err) => setErrorMsg(err instanceof ApiError ? err.message : "Error al iniciar TOTP."),
  });

  const confirmMutation = useMutation({
    mutationFn: () => confirmTOTPDevice(pendingEnroll!.device_id, confirmCode),
    onSuccess: async (res) => {
      setErrorMsg(null);
      setPendingEnroll(null);
      setConfirmCode("");
      setRecoveryCodes(res.recovery_codes);
      await queryClient.invalidateQueries({ queryKey: ["auth", "mfa", "devices"] });
    },
    onError: (err) => setErrorMsg(err instanceof ApiError ? err.message : "Código inválido."),
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => deleteMFADevice(id),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["auth", "mfa", "devices"] });
    },
  });

  return (
    <Card>
      <CardHeader>
        <CardTitle>Seguridad & MFA (TOTP / Passkeys)</CardTitle>
        <CardDescription>
          Protege tu cuenta con segundo factor TOTP y habilita Step-Up Auth para acciones críticas.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {errorMsg && <ErrorAlert title="Error de verificación MFA" message={errorMsg} />}

        {recoveryCodes && (
          <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-4 text-xs text-amber-200">
            <p className="font-semibold">Guarda tus códigos de respaldo de un solo uso:</p>
            <p className="mt-2 font-mono">{recoveryCodes.join(" · ")}</p>
          </div>
        )}

        {pendingEnroll ? (
          <div className="space-y-4 rounded-xl border border-white/10 bg-[#141418] p-4">
            <div className="flex flex-wrap items-start gap-5">
              <div
                role="img"
                aria-label="Código QR TOTP"
                className="shrink-0 rounded-xl bg-white p-3 shadow-sm"
              >
                <QRCodeSVG
                  value={pendingEnroll.otpauth_uri}
                  size={184}
                  level="M"
                  includeMargin
                  title="Código QR TOTP para app autenticadora"
                />
              </div>
              <div className="min-w-[240px] flex-1 space-y-3">
                <p className="text-sm font-medium text-zinc-200">
                  Escanea este código QR con Google Authenticator, Authy o 1Password, o ingresa la
                  clave manual:
                </p>
                <div className="flex flex-wrap items-center gap-2 rounded-lg border border-white/10 bg-[#0B0B0D] px-3 py-2">
                  <code className="flex-1 break-all font-mono text-xs text-orange-300">
                    {pendingEnroll.secret}
                  </code>
                  <button
                    type="button"
                    onClick={() => void handleCopySecret(pendingEnroll.secret)}
                    className="inline-flex items-center gap-1 rounded-md border border-white/10 bg-white/[0.04] px-2 py-1 text-[11px] font-medium text-zinc-200 transition hover:bg-white/[0.08]"
                  >
                    {copiedSecret ? (
                      <>
                        <Check className="h-3 w-3 text-emerald-400" aria-hidden="true" />
                        Copiado
                      </>
                    ) : (
                      <>
                        <Copy className="h-3 w-3" aria-hidden="true" />
                        Copiar clave
                      </>
                    )}
                  </button>
                </div>
                <div className="flex flex-wrap items-end gap-3">
                  <div className="min-w-[180px] flex-1">
                    <Input
                      label="Código de verificación (6 dígitos)"
                      inputMode="numeric"
                      maxLength={6}
                      value={confirmCode}
                      onChange={(e) => setConfirmCode(e.target.value)}
                      placeholder="123456"
                    />
                  </div>
                  <Button
                    onClick={() => confirmMutation.mutate()}
                    loading={confirmMutation.isPending}
                  >
                    Confirmar TOTP
                  </Button>
                  <Button
                    type="button"
                    variant="secondary"
                    onClick={() => {
                      setPendingEnroll(null);
                      setConfirmCode("");
                      setErrorMsg(null);
                    }}
                  >
                    Cancelar
                  </Button>
                </div>
              </div>
            </div>
          </div>
        ) : (
          <div className="flex flex-wrap items-end gap-3">
            <div className="min-w-[220px] flex-1">
              <Input
                label="Nombre del dispositivo TOTP"
                value={deviceName}
                onChange={(e) => setDeviceName(e.target.value)}
              />
            </div>
            <Button onClick={() => enrollMutation.mutate()} loading={enrollMutation.isPending}>
              Configurar TOTP
            </Button>
          </div>
        )}

        {devicesQuery.isLoading ? (
          <LoadingSkeleton label="Cargando dispositivos MFA..." />
        ) : devicesQuery.isError ? (
          <ErrorAlert message="No se pudieron cargar los dispositivos MFA." />
        ) : (
          <div className="space-y-2">
            <p className="text-xs text-zinc-400">
              Códigos de respaldo disponibles: {devicesQuery.data?.remaining_recovery_codes ?? 0}
            </p>
            <ul className="divide-y divide-slate-800/80">
              {devicesQuery.data?.devices.map((dev) => (
                <li key={dev.id} className="flex items-center justify-between py-2.5">
                  <div className="flex items-center gap-2">
                    <span className="text-sm text-zinc-200">{dev.name}</span>
                    <StatusBadge
                      status={dev.is_verified ? "ok" : "loading"}
                      label={`${dev.device_type.toUpperCase()} · ${dev.is_verified ? "Activo" : "Pendiente"}`}
                    />
                  </div>
                  <Button
                    variant="secondary"
                    onClick={() => deleteMutation.mutate(dev.id)}
                    aria-label={`Eliminar MFA ${dev.name}`}
                  >
                    <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                    Eliminar
                  </Button>
                </li>
              ))}
            </ul>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

export function SSOPanel({
  orgId,
  onStepUpRequired,
}: {
  orgId: string;
  onStepUpRequired: () => void;
}) {
  const queryClient = useQueryClient();
  const [name, setName] = useState("");
  const [issuerUrl, setIssuerUrl] = useState("");
  const [clientId, setClientId] = useState("");
  const [allowedDomains, setAllowedDomains] = useState("");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const ssoQuery = useQuery({
    queryKey: ["security", "sso", orgId],
    queryFn: () => fetchSSOProviders(orgId),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      createSSOProvider(orgId, {
        name,
        issuer_url: issuerUrl,
        client_id: clientId,
        allowed_domains: allowedDomains
          .split(",")
          .map((d) => d.trim())
          .filter(Boolean),
        default_role: "viewer",
        jit_provisioning: true,
      }),
    onSuccess: async () => {
      setErrorMsg(null);
      setName("");
      setIssuerUrl("");
      setClientId("");
      setAllowedDomains("");
      await queryClient.invalidateQueries({ queryKey: ["security", "sso", orgId] });
    },
    onError: (err) => {
      if (isStepUpError(err)) {
        onStepUpRequired();
        return;
      }
      setErrorMsg(err instanceof ApiError ? err.message : "No se pudo crear el proveedor SSO.");
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => deleteSSOProvider(orgId, id),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["security", "sso", orgId] });
    },
    onError: (err) => {
      if (isStepUpError(err)) onStepUpRequired();
    },
  });

  return (
    <Card>
      <CardHeader>
        <CardTitle>SSO OIDC Empresarial</CardTitle>
        <CardDescription>
          Federación con PKCE S256, validación JWKS y aprovisionamiento JIT de usuarios.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {errorMsg && <ErrorAlert message={errorMsg} />}
        <div className="grid gap-3 md:grid-cols-2">
          <Input
            label="Nombre del proveedor"
            placeholder="Okta Corporativo"
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
          <Input
            label="Issuer URL (HTTPS)"
            placeholder="https://idp.empresa.com"
            value={issuerUrl}
            onChange={(e) => setIssuerUrl(e.target.value)}
          />
          <Input
            label="Client ID"
            placeholder="nexoflow-oidc-client"
            value={clientId}
            onChange={(e) => setClientId(e.target.value)}
          />
          <Input
            label="Dominios permitidos (coma)"
            placeholder="empresa.com, filial.cl"
            value={allowedDomains}
            onChange={(e) => setAllowedDomains(e.target.value)}
          />
        </div>
        <Button onClick={() => createMutation.mutate()} loading={createMutation.isPending}>
          Registrar proveedor SSO
        </Button>

        {ssoQuery.isLoading ? (
          <LoadingSkeleton label="Cargando proveedores SSO..." />
        ) : (
          <ul className="divide-y divide-slate-800/80">
            {ssoQuery.data?.providers.map((p) => (
              <li key={p.id} className="flex items-center justify-between py-2.5">
                <div>
                  <p className="text-sm font-medium text-zinc-200">{p.name}</p>
                  <p className="font-mono text-xs text-zinc-400">{p.issuer_url}</p>
                </div>
                <Button variant="secondary" onClick={() => deleteMutation.mutate(p.id)}>
                  Eliminar
                </Button>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}

export function APIKeysPanel({
  orgId,
  onStepUpRequired,
}: {
  orgId: string;
  onStepUpRequired: () => void;
}) {
  const queryClient = useQueryClient();
  const [name, setName] = useState("");
  const [selectedScopes, setSelectedScopes] = useState<string[]>([
    "workflows:read",
    "workflows:execute",
  ]);
  const [createdRawKey, setCreatedRawKey] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const keysQuery = useQuery({
    queryKey: ["security", "api-keys", orgId],
    queryFn: () => fetchAPIKeys(orgId),
  });

  const createMutation = useMutation({
    mutationFn: () => createAPIKey(orgId, { name, scopes: selectedScopes }),
    onSuccess: async (res) => {
      setErrorMsg(null);
      setName("");
      setCreatedRawKey(res.raw_key);
      await queryClient.invalidateQueries({ queryKey: ["security", "api-keys", orgId] });
    },
    onError: (err) => {
      if (isStepUpError(err)) {
        onStepUpRequired();
        return;
      }
      setErrorMsg(err instanceof ApiError ? err.message : "No se pudo crear la API Key.");
    },
  });

  const revokeMutation = useMutation({
    mutationFn: (id: string) => revokeAPIKey(orgId, id),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["security", "api-keys", orgId] });
    },
    onError: (err) => {
      if (isStepUpError(err)) onStepUpRequired();
    },
  });

  function toggleScope(scope: string) {
    setSelectedScopes((prev) =>
      prev.includes(scope) ? prev.filter((s) => s !== scope) : [...prev, scope],
    );
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <KeyRound className="h-4 w-4 text-orange-400" aria-hidden="true" />
          API Keys con Scopes Granulares
        </CardTitle>
        <CardDescription>
          Credenciales máquina-a-máquina almacenadas como hash SHA-256 con permisos mínimos.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {errorMsg && <ErrorAlert message={errorMsg} />}

        {createdRawKey && (
          <div
            role="status"
            className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-4 text-xs text-emerald-200"
          >
            <p className="font-semibold">API Key generada (se muestra una sola vez):</p>
            <p className="mt-1 break-all font-mono">{createdRawKey}</p>
          </div>
        )}

        <div className="space-y-3">
          <Input
            label="Nombre de la API Key"
            placeholder="CI/CD Deploy Trigger"
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
          <div className="flex flex-wrap gap-2">
            {(keysQuery.data?.available_scopes ?? ["workflows:read", "workflows:execute"]).map(
              (scope) => {
                const active = selectedScopes.includes(scope);
                return (
                  <button
                    key={scope}
                    type="button"
                    onClick={() => toggleScope(scope)}
                    className={`rounded-md border px-2.5 py-1 font-mono text-xs ${
                      active
                        ? "border-orange-500/60 bg-orange-500/15 text-orange-200"
                        : "border-white/10 bg-[#141418] text-zinc-400"
                    }`}
                  >
                    {scope}
                  </button>
                );
              },
            )}
          </div>
          <Button
            onClick={() => createMutation.mutate()}
            loading={createMutation.isPending}
            disabled={!name.trim() || selectedScopes.length === 0}
          >
            Generar API Key
          </Button>
        </div>

        {keysQuery.isLoading ? (
          <LoadingSkeleton label="Cargando API Keys..." />
        ) : (
          <ul className="divide-y divide-slate-800/80">
            {keysQuery.data?.api_keys.map((k) => (
              <li key={k.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-medium text-zinc-200">{k.name}</span>
                    <span className="font-mono text-xs text-zinc-400">{k.key_prefix}...</span>
                    <StatusBadge
                      status={k.revoked_at ? "error" : "ok"}
                      label={k.revoked_at ? "Revocada" : "Activa"}
                    />
                  </div>
                  <p className="font-mono text-[11px] text-zinc-400">{k.scopes.join(", ")}</p>
                </div>
                {!k.revoked_at && (
                  <Button variant="secondary" onClick={() => revokeMutation.mutate(k.id)}>
                    Revocar
                  </Button>
                )}
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}

export function EgressFirewallPanel({
  orgId,
  onStepUpRequired,
}: {
  orgId: string;
  onStepUpRequired: () => void;
}) {
  const queryClient = useQueryClient();
  const [domainPattern, setDomainPattern] = useState("");
  const [description, setDescription] = useState("");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const egressQuery = useQuery({
    queryKey: ["security", "egress", orgId],
    queryFn: () => fetchEgressRules(orgId),
  });

  const toggleMutation = useMutation({
    mutationFn: (enabled: boolean) => updateEgressPolicy(orgId, enabled),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["security", "egress", orgId] });
    },
    onError: (err) => {
      if (isStepUpError(err)) onStepUpRequired();
    },
  });

  const createMutation = useMutation({
    mutationFn: () =>
      createEgressRule(orgId, {
        domain_pattern: domainPattern,
        allowed_ports: [443],
        description,
      }),
    onSuccess: async () => {
      setErrorMsg(null);
      setDomainPattern("");
      setDescription("");
      await queryClient.invalidateQueries({ queryKey: ["security", "egress", orgId] });
    },
    onError: (err) => {
      if (isStepUpError(err)) {
        onStepUpRequired();
        return;
      }
      setErrorMsg(err instanceof ApiError ? err.message : "No se pudo agregar la regla.");
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => deleteEgressRule(orgId, id),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["security", "egress", orgId] });
    },
    onError: (err) => {
      if (isStepUpError(err)) onStepUpRequired();
    },
  });

  const isEnabled = egressQuery.data?.egress_allowlist_enabled ?? false;

  return (
    <Card>
      <CardHeader className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <CardTitle>Egress Firewall (Allowlist Opt-In)</CardTitle>
          <CardDescription>
            La protección SSRF siempre está activa. Activa el allowlist para restringir salidas HTTP
            y Webhooks únicamente a dominios aprobados.
          </CardDescription>
        </div>
        <Button
          variant={isEnabled ? "danger" : "primary"}
          onClick={() => toggleMutation.mutate(!isEnabled)}
          loading={toggleMutation.isPending}
        >
          {isEnabled ? "Desactivar Allowlist" : "Activar Allowlist"}
        </Button>
      </CardHeader>
      <CardContent className="space-y-4">
        {errorMsg && <ErrorAlert message={errorMsg} />}
        <div className="grid gap-3 md:grid-cols-2">
          <Input
            label="Dominio permitido"
            placeholder="api.stripe.com o *.hubapi.com"
            value={domainPattern}
            onChange={(e) => setDomainPattern(e.target.value)}
          />
          <Input
            label="Descripción"
            placeholder="Pasarela de pagos"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
          />
        </div>
        <Button
          onClick={() => createMutation.mutate()}
          loading={createMutation.isPending}
          disabled={!domainPattern.trim()}
        >
          Agregar dominio permitido
        </Button>

        {egressQuery.isLoading ? (
          <LoadingSkeleton label="Cargando reglas Egress..." />
        ) : (
          <ul className="divide-y divide-slate-800/80">
            {egressQuery.data?.rules.map((r) => (
              <li key={r.id} className="flex items-center justify-between py-2.5">
                <div>
                  <p className="font-mono text-sm text-zinc-200">{r.domain_pattern}</p>
                  <p className="text-xs text-zinc-400">
                    Puertos: {r.allowed_ports.join(", ")}{" "}
                    {r.description ? `· ${r.description}` : ""}
                  </p>
                </div>
                <Button variant="secondary" onClick={() => deleteMutation.mutate(r.id)}>
                  Eliminar
                </Button>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}

export function KMSPanel({
  orgId,
  onStepUpRequired,
}: {
  orgId: string;
  onStepUpRequired: () => void;
}) {
  const queryClient = useQueryClient();
  const [feedback, setFeedback] = useState<string | null>(null);

  const kmsQuery = useQuery({
    queryKey: ["security", "kms", orgId],
    queryFn: () => fetchKMSStatus(orgId),
  });

  const rotateMutation = useMutation({
    mutationFn: () => rotateOrganizationDEK(orgId),
    onSuccess: async () => {
      setFeedback("DEK de organización rotada exitosamente.");
      await queryClient.invalidateQueries({ queryKey: ["security", "kms", orgId] });
    },
    onError: (err) => {
      if (isStepUpError(err)) onStepUpRequired();
    },
  });

  return (
    <Card>
      <CardHeader className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <CardTitle>Cifrado & KMS (Envelope Encryption)</CardTitle>
          <CardDescription>
            DEK dedicada por tenant envuelta por el proveedor KMS configurado.
          </CardDescription>
        </div>
        <Button onClick={() => rotateMutation.mutate()} loading={rotateMutation.isPending}>
          Rotar DEK
        </Button>
      </CardHeader>
      <CardContent className="space-y-4">
        {feedback && (
          <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-4 py-2 text-xs text-emerald-200">
            {feedback}
          </div>
        )}
        {kmsQuery.isLoading ? (
          <LoadingSkeleton label="Consultando estado KMS..." />
        ) : kmsQuery.isError ? (
          <ErrorAlert message="No se pudo consultar el estado KMS." />
        ) : (
          <div className="space-y-3">
            <p className="text-xs text-zinc-400">
              Proveedor activo:{" "}
              <span className="font-mono text-zinc-200">{kmsQuery.data?.active_provider}</span> ·
              KEK:{" "}
              <span className="font-mono text-zinc-200">{kmsQuery.data?.active_kek_key_id}</span>
            </p>
            <ul className="divide-y divide-slate-800/80">
              {kmsQuery.data?.envelopes.map((env) => (
                <li key={env.id} className="flex items-center justify-between py-2">
                  <span className="font-mono text-xs text-zinc-200">
                    DEK v{env.key_version} ({env.kms_provider} · {env.kek_key_id})
                  </span>
                  <StatusBadge
                    status={
                      env.status === "active"
                        ? "ok"
                        : env.status === "rotated"
                          ? "loading"
                          : "error"
                    }
                    label={env.status}
                  />
                </li>
              ))}
            </ul>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

export function AuditAndSIEMPanel({
  orgId,
  onStepUpRequired,
}: {
  orgId: string;
  onStepUpRequired: () => void;
}) {
  const queryClient = useQueryClient();
  const [name, setName] = useState("");
  const [endpointUrl, setEndpointUrl] = useState("");
  const [signingSecret, setSigningSecret] = useState("");
  const [siemFormat, setSiemFormat] = useState<"json" | "splunk_hec" | "datadog">("json");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const verifyQuery = useQuery({
    queryKey: ["security", "audit-verify", orgId],
    queryFn: () => verifyAuditChain(orgId),
    enabled: false,
  });

  const siemQuery = useQuery({
    queryKey: ["security", "siem", orgId],
    queryFn: () => fetchSIEMConfigs(orgId),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      createSIEMConfig(orgId, {
        name,
        endpoint_url: endpointUrl,
        signing_secret: signingSecret,
        siem_format: siemFormat,
      }),
    onSuccess: async () => {
      setErrorMsg(null);
      setName("");
      setEndpointUrl("");
      setSigningSecret("");
      await queryClient.invalidateQueries({ queryKey: ["security", "siem", orgId] });
    },
    onError: (err) => {
      if (isStepUpError(err)) {
        onStepUpRequired();
        return;
      }
      setErrorMsg(err instanceof ApiError ? err.message : "No se pudo crear el conector SIEM.");
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => deleteSIEMConfig(orgId, id),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["security", "siem", orgId] });
    },
    onError: (err) => {
      if (isStepUpError(err)) onStepUpRequired();
    },
  });

  const verification = verifyQuery.data?.verification;

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <CardTitle className="flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-emerald-400" aria-hidden="true" />
              Integridad de Auditoría (Cadena SHA-256)
            </CardTitle>
            <CardDescription>
              Verifica que ningún registro haya sido alterado o eliminado en PostgreSQL.
            </CardDescription>
          </div>
          <Button onClick={() => void verifyQuery.refetch()} loading={verifyQuery.isFetching}>
            Verificar integridad
          </Button>
        </CardHeader>
        {verification && (
          <CardContent>
            <div
              role="status"
              className={`rounded-xl border px-4 py-3 text-xs ${
                verification.is_valid
                  ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-200"
                  : "border-red-500/30 bg-red-500/10 text-red-200"
              }`}
            >
              <p className="font-semibold">
                {verification.is_valid ? "Cadena íntegra" : "Manipulación detectada"} ·{" "}
                {verification.verified_entries}/{verification.total_entries} registros verificados
              </p>
              <p className="mt-1">{verification.reason}</p>
            </div>
          </CardContent>
        )}
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Exportación SIEM (Splunk / Datadog / Webhook HMAC)</CardTitle>
          <CardDescription>
            Envía automáticamente cada evento de auditoría firmado con HMAC-SHA256.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {errorMsg && <ErrorAlert message={errorMsg} />}
          <div className="grid gap-3 md:grid-cols-2">
            <Input
              label="Nombre del conector"
              placeholder="Splunk Producción"
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
            <Input
              label="Endpoint HTTPS"
              placeholder="https://siem.empresa.com/events"
              value={endpointUrl}
              onChange={(e) => setEndpointUrl(e.target.value)}
            />
            <Input
              label="Secreto de firma HMAC"
              type="password"
              placeholder="••••••••••••"
              value={signingSecret}
              onChange={(e) => setSigningSecret(e.target.value)}
            />
            <div>
              <label className="mb-1.5 block text-xs font-medium text-zinc-300">Formato SIEM</label>
              <select
                value={siemFormat}
                onChange={(e) => setSiemFormat(e.target.value as "json" | "splunk_hec" | "datadog")}
                className="w-full rounded-lg border border-white/10 bg-[#121216] px-3 py-2 text-sm text-zinc-100"
              >
                <option value="json">JSON Webhook</option>
                <option value="splunk_hec">Splunk HEC</option>
                <option value="datadog">Datadog Logs</option>
              </select>
            </div>
          </div>
          <Button onClick={() => createMutation.mutate()} loading={createMutation.isPending}>
            Guardar conector SIEM
          </Button>

          {siemQuery.isLoading ? (
            <LoadingSkeleton label="Cargando conectores SIEM..." />
          ) : (
            <ul className="divide-y divide-slate-800/80">
              {siemQuery.data?.siem_configs.map((cfg) => (
                <li key={cfg.id} className="flex items-center justify-between py-2.5">
                  <div>
                    <p className="text-sm font-medium text-zinc-200">
                      {cfg.name} ({cfg.siem_format})
                    </p>
                    <p className="font-mono text-xs text-zinc-400">{cfg.endpoint_url}</p>
                  </div>
                  <Button variant="secondary" onClick={() => deleteMutation.mutate(cfg.id)}>
                    Eliminar
                  </Button>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
