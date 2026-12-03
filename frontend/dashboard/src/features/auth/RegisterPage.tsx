import { useState, type FormEvent } from "react";
import { CheckCircle2 } from "lucide-react";
import { Link } from "react-router";
import { z } from "zod";
import { Button } from "@/components/Button";
import { Card, CardContent } from "@/components/Card";
import { Input } from "@/components/Input";
import { AuthSplitLayout } from "@/layouts/AuthSplitLayout";
import { ApiError } from "@/lib/apiClient";
import { register } from "@/services/authService";

const registerSchema = z.object({
  full_name: z.string().min(2, "Ingresa tu nombre completo (mínimo 2 caracteres)."),
  email: z.string().email("Ingresa un correo electrónico válido."),
  password: z.string().min(12, "La contraseña debe tener al menos 12 caracteres."),
});

/**
 * Página de registro de nuevas cuentas en NexoFlow.
 */
export function RegisterPage() {
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fieldErrors, setFieldErrors] = useState<{
    full_name?: string;
    email?: string;
    password?: string;
  }>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setFormError(null);
    const parsed = registerSchema.safeParse({ full_name: fullName, email, password });
    if (!parsed.success) {
      const flat = parsed.error.flatten().fieldErrors;
      setFieldErrors({
        full_name: flat.full_name?.[0],
        email: flat.email?.[0],
        password: flat.password?.[0],
      });
      return;
    }

    setFieldErrors({});
    setSubmitting(true);
    try {
      const res = await register(parsed.data);
      setSuccessMsg(res.detail);
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : "No fue posible crear la cuenta.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AuthSplitLayout>
      <div className="space-y-1.5">
        <h1 className="font-display text-2xl font-semibold tracking-[-0.025em] text-white">
          Crear cuenta en NexoFlow
        </h1>
        <p className="text-sm text-zinc-400">
          Automatiza procesos empresariales con aislamiento RLS.
        </p>
      </div>

      <Card>
        <CardContent>
          {successMsg ? (
            <div className="space-y-4 text-center">
              <CheckCircle2 className="mx-auto h-10 w-10 text-emerald-400" aria-hidden="true" />
              <p className="text-sm text-zinc-200">{successMsg}</p>
              <Link
                to="/login"
                className="inline-flex w-full items-center justify-center rounded-md bg-[#FAFAFA] px-4 py-2 text-sm font-semibold text-[#0B0B0D] hover:bg-zinc-200"
              >
                Ir a iniciar sesión
              </Link>
            </div>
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
                label="Nombre completo"
                placeholder="Marco Fuentes"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                error={fieldErrors.full_name}
              />

              <Input
                label="Correo corporativo"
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
                autoComplete="new-password"
                hint="Mínimo 12 caracteres."
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                error={fieldErrors.password}
              />

              <Button type="submit" loading={submitting} className="w-full">
                {submitting ? "Creando cuenta..." : "Crear cuenta"}
              </Button>
            </form>
          )}
        </CardContent>
      </Card>

      <p className="text-center text-xs text-zinc-400">
        ¿Ya tienes cuenta?{" "}
        <Link to="/login" className="font-medium text-orange-400 hover:text-orange-300">
          Inicia sesión
        </Link>
      </p>
    </AuthSplitLayout>
  );
}
