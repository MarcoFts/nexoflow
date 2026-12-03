import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Trash2, UserPlus, Users } from "lucide-react";
import { useAuth } from "@/app/AuthContext";
import { Button } from "@/components/Button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/Card";
import { EmptyState, ErrorAlert, LoadingSkeleton, PageHeader } from "@/components/FeedbackStates";
import { Input } from "@/components/Input";
import { OnboardingOrganizationPage } from "@/features/auth/OnboardingOrganizationPage";
import { ApiError } from "@/lib/apiClient";
import {
  addMember,
  fetchMembers,
  removeMember,
  updateMemberRole,
} from "@/services/organizationService";
import type { OrganizationRole } from "@/types/organization";

const ROLE_OPTIONS: { value: OrganizationRole; label: string }[] = [
  { value: "owner", label: "Organization Owner" },
  { value: "admin", label: "Organization Admin" },
  { value: "developer", label: "Workflow Developer" },
  { value: "operator", label: "Operator" },
  { value: "viewer", label: "Viewer" },
];

/**
 * Gestión de miembros y roles RBAC de la organización activa.
 */
export function TeamPage() {
  const { activeOrgId } = useAuth();
  const queryClient = useQueryClient();
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<OrganizationRole>("developer");
  const [feedbackError, setFeedbackError] = useState<string | null>(null);

  const membersQuery = useQuery({
    queryKey: ["organizations", activeOrgId, "members"],
    queryFn: () => fetchMembers(activeOrgId!),
    enabled: Boolean(activeOrgId),
  });

  const addMutation = useMutation({
    mutationFn: () => addMember(activeOrgId!, { email, role }),
    onSuccess: async () => {
      setEmail("");
      setFeedbackError(null);
      await queryClient.invalidateQueries({ queryKey: ["organizations", activeOrgId, "members"] });
    },
    onError: (err) => {
      setFeedbackError(err instanceof ApiError ? err.message : "No se pudo agregar al miembro.");
    },
  });

  const updateRoleMutation = useMutation({
    mutationFn: ({ memberId, newRole }: { memberId: string; newRole: OrganizationRole }) =>
      updateMemberRole(activeOrgId!, memberId, newRole),
    onSuccess: async () => {
      setFeedbackError(null);
      await queryClient.invalidateQueries({ queryKey: ["organizations", activeOrgId, "members"] });
    },
    onError: (err) => {
      setFeedbackError(err instanceof ApiError ? err.message : "No se pudo actualizar el rol.");
    },
  });

  const removeMutation = useMutation({
    mutationFn: (memberId: string) => removeMember(activeOrgId!, memberId),
    onSuccess: async () => {
      setFeedbackError(null);
      await queryClient.invalidateQueries({ queryKey: ["organizations", activeOrgId, "members"] });
    },
    onError: (err) => {
      setFeedbackError(err instanceof ApiError ? err.message : "No se pudo remover al miembro.");
    },
  });

  if (!activeOrgId) {
    return <OnboardingOrganizationPage />;
  }

  function handleAdd(event: FormEvent) {
    event.preventDefault();
    if (!email.trim()) return;
    addMutation.mutate();
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Team & Members"
        description="Administra los miembros de tu organización y sus permisos RBAC."
      />

      {feedbackError && <ErrorAlert title="Operación rechazada" message={feedbackError} />}

      <Card>
        <CardHeader>
          <CardTitle>Agregar miembro</CardTitle>
          <CardDescription>
            El usuario debe contar con una cuenta registrada en NexoFlow.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form
            onSubmit={handleAdd}
            className="grid gap-4 sm:grid-cols-[1fr_220px_auto] sm:items-end"
          >
            <Input
              label="Correo electrónico"
              type="email"
              placeholder="colaborador@empresa.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
            <div className="space-y-1.5">
              <label htmlFor="member-role" className="block text-xs font-medium text-zinc-300">
                Rol RBAC
              </label>
              <select
                id="member-role"
                value={role}
                onChange={(e) => setRole(e.target.value as OrganizationRole)}
                className="w-full rounded-lg border border-white/[0.08] bg-[#0B0B0D] px-3 py-2 text-sm text-zinc-100 focus:border-orange-500 focus:outline-none"
              >
                {ROLE_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>
            <Button type="submit" loading={addMutation.isPending}>
              <UserPlus className="h-4 w-4" aria-hidden="true" />
              Agregar
            </Button>
          </form>
        </CardContent>
      </Card>

      {membersQuery.isLoading ? (
        <LoadingSkeleton label="Cargando miembros..." />
      ) : membersQuery.isError ? (
        <ErrorAlert
          message={
            membersQuery.error instanceof ApiError
              ? membersQuery.error.message
              : "Error al cargar miembros."
          }
          onRetry={() => void membersQuery.refetch()}
        />
      ) : (membersQuery.data?.members.length ?? 0) === 0 ? (
        <EmptyState
          icon={<Users className="h-5 w-5" />}
          title="Sin miembros activos"
          description="Agrega colaboradores para empezar a construir flujos."
        />
      ) : (
        <Card>
          <CardHeader>
            <CardTitle>Miembros activos ({membersQuery.data?.members.length})</CardTitle>
          </CardHeader>
          <CardContent className="p-0">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-white/[0.08] text-xs text-zinc-400">
                  <tr>
                    <th className="px-5 py-3 font-medium">Usuario</th>
                    <th className="px-5 py-3 font-medium">Rol</th>
                    <th className="px-5 py-3 text-right font-medium">Acciones</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {membersQuery.data?.members.map((member) => (
                    <tr key={member.id}>
                      <td className="px-5 py-3.5">
                        <p className="font-medium text-zinc-200">{member.full_name}</p>
                        <p className="text-xs text-zinc-400">{member.email}</p>
                      </td>
                      <td className="px-5 py-3.5">
                        <select
                          aria-label={`Rol de ${member.email}`}
                          value={member.role}
                          onChange={(e) =>
                            updateRoleMutation.mutate({
                              memberId: member.id,
                              newRole: e.target.value as OrganizationRole,
                            })
                          }
                          className="rounded-md border border-white/[0.08] bg-[#0B0B0D] px-2.5 py-1 text-xs text-zinc-200"
                        >
                          {ROLE_OPTIONS.map((opt) => (
                            <option key={opt.value} value={opt.value}>
                              {opt.label}
                            </option>
                          ))}
                        </select>
                      </td>
                      <td className="px-5 py-3.5 text-right">
                        <Button
                          variant="danger"
                          onClick={() => removeMutation.mutate(member.id)}
                          aria-label={`Remover a ${member.email}`}
                        >
                          <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
