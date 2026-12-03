import { useState, type FormEvent } from "react";
import { Building2 } from "lucide-react";
import { useAuth } from "@/app/AuthContext";
import { Button } from "@/components/Button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/Card";
import { Input } from "@/components/Input";
import { ApiError } from "@/lib/apiClient";
import { createOrganization } from "@/services/organizationService";

/**
 * Formulario reutilizable para crear una organización (onboarding o modal).
 */
export function CreateOrganizationForm({ onSuccess }: { onSuccess?: () => void }) {
  const { refreshProfile, setActiveOrgId } = useAuth();
  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    if (name.trim().length < 2) {
      setError("El nombre debe tener al menos 2 caracteres.");
      return;
    }

    setSubmitting(true);
    try {
      const res = await createOrganization({
        name: name.trim(),
        slug: slug.trim() || undefined,
      });
      await refreshProfile();
      setActiveOrgId(res.organization.id);
      onSuccess?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "No fue posible crear la organización.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
      {error && (
        <div
          role="alert"
          className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3.5 py-2 text-xs text-rose-200"
        >
          {error}
        </div>
      )}
      <Input
        label="Nombre de la organización"
        placeholder="Acme Operaciones SpA"
        value={name}
        onChange={(e) => setName(e.target.value)}
      />
      <Input
        label="Slug (opcional)"
        placeholder="acme-operaciones"
        hint="Identificador único en URL. Si lo dejas vacío se generará automáticamente."
        value={slug}
        onChange={(e) => setSlug(e.target.value)}
      />
      <Button type="submit" loading={submitting} className="w-full">
        {submitting ? "Creando..." : "Crear organización"}
      </Button>
    </form>
  );
}

/**
 * Pantalla guiada cuando un usuario autenticado aún no pertenece a ninguna organización.
 */
export function OnboardingOrganizationPage() {
  return (
    <div className="mx-auto max-w-lg py-10">
      <Card>
        <CardHeader>
          <div className="mb-2 flex h-10 w-10 items-center justify-center rounded-lg bg-orange-500/15 text-orange-400">
            <Building2 className="h-5 w-5" aria-hidden="true" />
          </div>
          <CardTitle>Crea tu primera organización</CardTitle>
          <CardDescription>
            Cada organización mantiene sus propios workflows, miembros, integraciones y registros
            aislados.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <CreateOrganizationForm />
        </CardContent>
      </Card>
    </div>
  );
}
