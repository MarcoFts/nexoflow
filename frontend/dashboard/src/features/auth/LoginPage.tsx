import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";
import { z } from "zod";
import { useAuth } from "@/app/AuthContext";
import { Button } from "@/components/Button";
import { Card, CardContent } from "@/components/Card";
import { Input } from "@/components/Input";
import { AuthSplitLayout } from "@/layouts/AuthSplitLayout";
import { ApiError } from "@/lib/apiClient";
import { startSsoOidc } from "@/services/authService";

const loginSchema = z.object({
  email: z.string().email("Ingresa un correo electrónico válido."),
  password: z.string().min(1, "Ingresa tu contraseña."),
});

/**
 * Página de inicio de sesión de NexoFlow con soporte MFA en 2 fases y SSO OIDC.
 */
export function LoginPage() {
  const { login, completeMfaLogin } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fieldErrors, setFieldErrors] = useState<{ email?: string; password?: string }>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const [mfaChallengeToken, setMfaChallengeToken] = useState<string | null>(null);
  const [mfaCode, setMfaCode] = useState("");
  const [useRecovery, setUseRecovery] = useState(false);

  const [ssoMode, setSsoMode] = useState(false);
  const [orgSlug, setOrgSlug] = useState("");

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setFormError(null);
    const parsed = loginSchema.safeParse({ email, password });
    if (!parsed.success) {
      const flat = parsed.error.flatten().fieldErrors;
      setFieldErrors({ email: flat.email?.[0], password: flat.password?.[0] });
      return;
    }

    setFieldErrors({});
    setSubmitting(true);
    try {
      const res = await login(parsed.data.email, parsed.data.password);
      if (res?.mfaRequired && res.challengeToken) {
        setMfaChallengeToken(res.challengeToken);
        return;
      }
      navigate("/", { replace: true });
    } catch (err) {
      setFormError(
        err instanceof ApiError
          ? err.message
          : "No fue posible iniciar sesión. Intenta nuevamente.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  async function handleMfaSubmit(event: FormEvent) {
    event.preventDefault();
    if (!mfaChallengeToken || !mfaCode.trim()) return;
    setFormError(null);
    setSubmitting(true);
    try {
      await completeMfaLogin?.(mfaChallengeToken, mfaCode.trim(), useRecovery);
      navigate("/", { replace: true });
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : "Código MFA inválido o expirado.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleSsoSubmit(event: FormEvent) {
    event.preventDefault();
    if (!orgSlug.trim()) return;
    setFormError(null);
    setSubmitting(true);
    try {
      const res = await startSsoOidc({
        organization_slug: orgSlug.trim(),
        redirect_uri: `${window.location.origin}/login`,
      });
      window.location.assign(res.authorization_url);
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : "No fue posible iniciar SSO OIDC.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AuthSplitLayout>
      <div className="space-y-1.5">
        <h1 className="font-display text-2xl font-semibold tracking-[-0.025em] text-white">
          {mfaChallengeToken ? "Verificación MFA" : "Inicia sesión en NexoFlow"}
        </h1>
        <p className="text-sm text-zinc-400">
          {mfaChallengeToken
            ? "Ingresa el código de tu aplicación autenticadora o un código de respaldo."
            : "Accede a tu espacio de automatización multi-tenant."}
        </p>
      </div>

      <Card>
        <CardContent>
          {mfaChallengeToken ? (
            <form onSubmit={(e) => void handleMfaSubmit(e)} className="space-y-4">
              {formError && (
                <div
                  role="alert"
                  className="rounded-md border border-red-500/30 bg-red-500/10 px-3.5 py-2.5 text-xs text-red-200"
                >
                  {formError}
                </div>
              )}

              <Input
                label={useRecovery ? "Código de respaldo" : "Código TOTP (6 dígitos)"}
                placeholder={useRecovery ? "AB12-CD34" : "123456"}
                value={mfaCode}
                onChange={(e) => setMfaCode(e.target.value)}
              />

              <div className="flex items-center justify-between text-xs">
                <button
                  type="button"
                  onClick={() => {
                    setUseRecovery((prev) => !prev);
                    setMfaCode("");
                  }}
                  className="font-medium text-orange-400 hover:text-orange-300"
                >
                  {useRecovery ? "Usar código TOTP" : "Usar código de respaldo"}
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setMfaChallengeToken(null);
                    setMfaCode("");
                  }}
                  className="text-zinc-400 hover:text-zinc-200"
                >
                  Volver
                </button>
              </div>

              <Button type="submit" loading={submitting} className="w-full">
                Verificar y entrar
              </Button>
            </form>
          ) : ssoMode ? (
            <form onSubmit={(e) => void handleSsoSubmit(e)} className="space-y-4">
              {formError && (
                <div
                  role="alert"
                  className="rounded-md border border-red-500/30 bg-red-500/10 px-3.5 py-2.5 text-xs text-red-200"
                >
                  {formError}
                </div>
              )}

              <Input
                label="Slug de organización"
                placeholder="acme-corp"
                value={orgSlug}
                onChange={(e) => setOrgSlug(e.target.value)}
              />

              <Button type="submit" loading={submitting} className="w-full">
                Continuar con SSO OIDC
              </Button>

              <button
                type="button"
                onClick={() => {
                  setSsoMode(false);
                  setFormError(null);
                }}
                className="w-full text-center text-xs text-zinc-400 hover:text-zinc-200"
              >
                Volver a correo y contraseña
              </button>
            </form>
          ) : (
            <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4" noValidate>
              {formError && (
                <div
                  role="alert"
                  className="rounded-md border border-red-500/30 bg-red-500/10 px-3.5 py-2.5 text-xs text-red-200"
                >
                  {formError}
                </div>
              )}

              <Input
                label="Correo electrónico"
                type="email"
                autoComplete="email"
                placeholder="nombre@empresa.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                error={fieldErrors.email}
              />

              <Input
                label="Contraseña"
                type="password"
                autoComplete="current-password"
                placeholder="••••••••••••"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                error={fieldErrors.password}
              />

              <div className="flex items-center justify-between">
                <button
                  type="button"
                  onClick={() => {
                    setSsoMode(true);
                    setFormError(null);
                  }}
                  className="text-xs font-medium text-zinc-400 hover:text-zinc-200"
                >
                  Entrar con SSO OIDC
                </button>
                <Link
                  to="/forgot-password"
                  className="text-xs font-medium text-orange-400 hover:text-orange-300"
                >
                  ¿Olvidaste tu contraseña?
                </Link>
              </div>

              <Button type="submit" loading={submitting} className="w-full">
                {submitting ? "Ingresando..." : "Iniciar sesión"}
              </Button>
            </form>
          )}
        </CardContent>
      </Card>

      <p className="text-center text-xs text-zinc-400">
        ¿Aún no tienes cuenta?{" "}
        <Link to="/register" className="font-medium text-orange-400 hover:text-orange-300">
          Crear cuenta
        </Link>
      </p>
    </AuthSplitLayout>
  );
}
