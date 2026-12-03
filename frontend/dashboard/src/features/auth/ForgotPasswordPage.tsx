import { useState, type FormEvent } from "react";
import { Link } from "react-router";
import { z } from "zod";
import { Button } from "@/components/Button";
import { Card, CardContent } from "@/components/Card";
import { Input } from "@/components/Input";
import { AuthSplitLayout } from "@/layouts/AuthSplitLayout";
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
    <AuthSplitLayout>
      <div className="space-y-1.5">
        <h1 className="font-display text-2xl font-semibold tracking-[-0.025em] text-white">
          Recuperar contraseña
        </h1>
        <p className="text-sm text-zinc-400">
          Recibirás instrucciones si el correo está registrado.
        </p>
      </div>

      <Card>
        <CardContent>
          {sentMessage ? (
            <div className="space-y-4 text-center">
              <p className="text-sm text-zinc-200">{sentMessage}</p>
              <Link
                to="/login"
                className="inline-flex w-full items-center justify-center rounded-md bg-[#FAFAFA] px-4 py-2 text-sm font-semibold text-[#0B0B0D] hover:bg-zinc-200"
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

      <p className="text-center text-xs text-zinc-400">
        <Link to="/login" className="font-medium text-orange-400 hover:text-orange-300">
          Volver a iniciar sesión
        </Link>
      </p>
    </AuthSplitLayout>
  );
}
