import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { GitBranch, Plus, Search } from "lucide-react";
import { Link, useNavigate } from "react-router";
import { useAuth } from "@/app/AuthContext";
import { Button } from "@/components/Button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/Card";
import { EmptyState, ErrorAlert, LoadingSkeleton, PageHeader } from "@/components/FeedbackStates";
import { Input } from "@/components/Input";
import { StatusBadge } from "@/components/StatusBadge";
import { OnboardingOrganizationPage } from "@/features/auth/OnboardingOrganizationPage";
import { ApiError } from "@/lib/apiClient";
import { createWorkflow, fetchWorkflows } from "@/services/workflowService";

/**
 * Listado de workflows de la organización con creación y acceso al Flow Builder.
 */
export function WorkflowsListPage() {
  const { activeOrgId } = useAuth();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [search, setSearch] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [createError, setCreateError] = useState<string | null>(null);

  const workflowsQuery = useQuery({
    queryKey: ["organizations", activeOrgId, "workflows"],
    queryFn: () => fetchWorkflows(activeOrgId!),
    enabled: Boolean(activeOrgId),
  });

  const createMutation = useMutation({
    mutationFn: () => createWorkflow(activeOrgId!, { name: name.trim(), description }),
    onSuccess: async (res) => {
      setCreateError(null);
      setName("");
      setDescription("");
      setShowCreate(false);
      await queryClient.invalidateQueries({
        queryKey: ["organizations", activeOrgId, "workflows"],
      });
      navigate(`/workflows/${res.workflow.id}`);
    },
    onError: (err) => {
      setCreateError(err instanceof ApiError ? err.message : "No se pudo crear el workflow.");
    },
  });

  if (!activeOrgId) {
    return <OnboardingOrganizationPage />;
  }

  function handleCreate(event: FormEvent) {
    event.preventDefault();
    if (name.trim().length < 2) {
      setCreateError("Ingresa un nombre de al menos 2 caracteres.");
      return;
    }
    createMutation.mutate();
  }

  const filtered = (workflowsQuery.data?.workflows ?? []).filter((wf) =>
    wf.name.toLowerCase().includes(search.toLowerCase()),
  );

  return (
    <div className="space-y-6">
      <PageHeader
        title="Workflows"
        description="Diseña, versiona y valida procesos automatizados con Flow Builder."
        actions={
          <Button onClick={() => setShowCreate((prev) => !prev)}>
            <Plus className="h-4 w-4" aria-hidden="true" />
            Nuevo workflow
          </Button>
        }
      />

      {showCreate && (
        <Card>
          <CardHeader>
            <CardTitle>Crear workflow</CardTitle>
            <CardDescription>
              Se inicializará con una versión v1 válida lista para editar en el lienzo.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleCreate} className="space-y-4">
              {createError && <ErrorAlert title="No se pudo crear" message={createError} />}
              <div className="grid gap-4 sm:grid-cols-2">
                <Input
                  label="Nombre del workflow"
                  placeholder="Facturación automática"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                />
                <Input
                  label="Descripción"
                  placeholder="Procesamiento y aprobación de facturas"
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                />
              </div>
              <div className="flex justify-end gap-2">
                <Button variant="secondary" type="button" onClick={() => setShowCreate(false)}>
                  Cancelar
                </Button>
                <Button type="submit" loading={createMutation.isPending}>
                  Crear y abrir editor
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      )}

      <div className="relative max-w-sm">
        <Search
          className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-zinc-500"
          aria-hidden="true"
        />
        <input
          type="search"
          aria-label="Buscar workflows"
          placeholder="Buscar workflows..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className="w-full rounded-lg border border-white/[0.08] bg-[#121215] py-2 pr-3 pl-9 text-sm text-zinc-100 placeholder:text-zinc-500 focus:border-orange-500 focus:outline-none"
        />
      </div>

      {workflowsQuery.isLoading ? (
        <LoadingSkeleton label="Cargando workflows..." />
      ) : workflowsQuery.isError ? (
        <ErrorAlert
          message={
            workflowsQuery.error instanceof ApiError
              ? workflowsQuery.error.message
              : "Error al cargar workflows."
          }
          onRetry={() => void workflowsQuery.refetch()}
        />
      ) : filtered.length === 0 ? (
        <EmptyState
          icon={<GitBranch className="h-5 w-5" />}
          title="Sin workflows creados"
          description="Crea tu primer workflow para abrir el editor visual Flow Builder."
        />
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {filtered.map((wf) => (
            <Link
              key={wf.id}
              to={`/workflows/${wf.id}`}
              className="group rounded-xl border border-white/[0.08] bg-[#121215]/60 p-5 transition hover:border-orange-500/50 hover:bg-[#121215]"
            >
              <div className="flex items-start justify-between gap-2">
                <h2 className="font-semibold text-white group-hover:text-orange-300">{wf.name}</h2>
                <StatusBadge
                  status={wf.status === "active" ? "ok" : "loading"}
                  label={`v${wf.current_version_number} · ${wf.status}`}
                />
              </div>
              <p className="mt-2 line-clamp-2 text-xs text-zinc-400">
                {wf.description || "Sin descripción"}
              </p>
              <p className="mt-4 text-[11px] text-zinc-500">
                Actualizado: {new Date(wf.updated_at).toLocaleDateString("es-CL")}
              </p>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
