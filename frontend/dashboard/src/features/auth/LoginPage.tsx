import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";
import { z } from "zod";
import { useAuth } from "@/app/AuthContext";
import { Button } from "@/components/Button";
import { Card, CardContent } from "@/components/Card";
import { Input } from "@/components/Input";
import { AuthSplitLayout } from "@/layouts/AuthSplitLayout";
import { ApiError } from "@/lib/apiClient";

const loginSchema = z.object({
  email: z.string().email("Ingresa un correo electrónico válido."),
  password: z.string().min(1, "Ingresa tu contraseña."),
});

/**
 * Página de inicio de sesión de NexoFlow.
 */
export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fieldErrors, setFieldErrors] = useState<{ email?: string; password?: string }>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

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
      await login(parsed.data.email, parsed.data.password);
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

  return (
    <AuthSplitLayout>
      <div className="space-y-1.5">
        <h1 className="font-display text-2xl font-semibold tracking-[-0.025em] text-white">
          Inicia sesión en NexoFlow
        </h1>
        <p className="text-sm text-zinc-400">Accede a tu espacio de automatización multi-tenant.</p>
      </div>

      <Card>
        <CardContent>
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

            <div className="flex justify-end">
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
