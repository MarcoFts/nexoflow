import { useState, type FormEvent } from "react";
import { CheckCircle2, Workflow } from "lucide-react";
import { Link } from "react-router";
import { z } from "zod";
import { Button } from "@/components/Button";
import { Card, CardContent } from "@/components/Card";
import { Input } from "@/components/Input";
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
    <div className="flex min-h-screen items-center justify-center bg-slate-950 px-4 py-12">
      <div className="w-full max-w-md space-y-6">
        <div className="text-center">
          <div className="mx-auto mb-3 flex h-11 w-11 items-center justify-center rounded-xl bg-indigo-500/15 text-indigo-400 ring-1 ring-indigo-500/30">
            <Workflow className="h-6 w-6" aria-hidden="true" />
          </div>
          <h1 className="text-2xl font-semibold tracking-tight text-white">
            Crear cuenta en NexoFlow
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Automatiza procesos empresariales con seguridad.
          </p>
        </div>

        <Card>
          <CardContent>
            {successMsg ? (
              <div className="space-y-4 text-center">
                <CheckCircle2 className="mx-auto h-10 w-10 text-emerald-400" aria-hidden="true" />
                <p className="text-sm text-slate-200">{successMsg}</p>
                <Link
                  to="/login"
                  className="inline-flex w-full items-center justify-center rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500"
                >
                  Ir a iniciar sesión
                </Link>
              </div>
            ) : (
              <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4" noValidate>
                {formError && (
                  <div
                    role="alert"
                    className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3.5 py-2.5 text-xs text-rose-200"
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

        <p className="text-center text-xs text-slate-400">
          ¿Ya tienes cuenta?{" "}
          <Link to="/login" className="font-medium text-indigo-400 hover:text-indigo-300">
            Inicia sesión
          </Link>
        </p>
      </div>
    </div>
  );
}
