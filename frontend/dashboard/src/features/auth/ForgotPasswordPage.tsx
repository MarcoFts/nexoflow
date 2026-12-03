import { useState, type FormEvent } from "react";
import { Workflow } from "lucide-react";
import { Link } from "react-router";
import { z } from "zod";
import { Button } from "@/components/Button";
import { Card, CardContent } from "@/components/Card";
import { Input } from "@/components/Input";
import { ApiError } from "@/lib/apiClient";
import { requestPasswordReset } from "@/services/authService";

const schema = z.object({
  email: z.string().email("Ingresa un correo electrónico válido."),
});

/**
 * Página de solicitud de recuperación de contraseña.
 */
export function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [sentMessage, setSentMessage] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    const parsed = schema.safeParse({ email });
    if (!parsed.success) {
      setError(parsed.error.flatten().fieldErrors.email?.[0] ?? "Correo inválido.");
      return;
    }

    setSubmitting(true);
    try {
      const res = await requestPasswordReset(parsed.data.email);
      setSentMessage(res.detail);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "No fue posible procesar la solicitud.");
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
          <h1 className="text-2xl font-semibold tracking-tight text-white">Recuperar contraseña</h1>
          <p className="mt-1 text-sm text-slate-400">
            Recibirás instrucciones si el correo está registrado.
          </p>
        </div>

        <Card>
          <CardContent>
            {sentMessage ? (
              <div className="space-y-4 text-center">
                <p className="text-sm text-slate-200">{sentMessage}</p>
                <Link
                  to="/login"
                  className="inline-flex w-full items-center justify-center rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500"
                >
                  Volver al inicio de sesión
                </Link>
              </div>
            ) : (
              <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4" noValidate>
                <Input
                  label="Correo electrónico"
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  error={error ?? undefined}
                />
                <Button type="submit" loading={submitting} className="w-full">
                  {submitting ? "Enviando..." : "Enviar instrucciones"}
                </Button>
              </form>
            )}
          </CardContent>
        </Card>

        <p className="text-center text-xs text-slate-400">
          <Link to="/login" className="font-medium text-indigo-400 hover:text-indigo-300">
            Volver a iniciar sesión
          </Link>
        </p>
      </div>
    </div>
  );
}
