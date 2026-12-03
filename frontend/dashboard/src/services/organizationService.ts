import { apiRequest } from "@/lib/apiClient";
import type {
  DashboardSummary,
  Organization,
  OrganizationMember,
  OrganizationRole,
} from "@/types/organization";

/**
 * Lista las organizaciones a las que pertenece el usuario autenticado.
 */
export function fetchOrganizations(): Promise<{ organizations: Organization[] }> {
  return apiRequest<{ organizations: Organization[] }>("/organizations/");
}

/**
 * Crea una nueva organización y asigna al creador como Owner.
 */
export function createOrganization(payload: {
  name: string;
  slug?: string;
}): Promise<{ organization: Organization }> {
  return apiRequest<{ organization: Organization }>("/organizations/", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

/**
 * Actualiza los datos básicos de una organización.
 */
export function updateOrganization(
  orgId: string,
  payload: { name?: string },
): Promise<{ organization: Organization }> {
  return apiRequest<{ organization: Organization }>(`/organizations/${orgId}/`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

/**
 * Obtiene métricas operativas y actividad reciente del Dashboard.
 */
export function fetchDashboard(orgId: string): Promise<DashboardSummary> {
  return apiRequest<DashboardSummary>(`/organizations/${orgId}/dashboard/`);
}

/**
 * Lista los miembros activos de una organización.
 */
export function fetchMembers(orgId: string): Promise<{ members: OrganizationMember[] }> {
  return apiRequest<{ members: OrganizationMember[] }>(`/organizations/${orgId}/members/`);
}

/**
 * Agrega un miembro existente por correo electrónico y rol RBAC.
 */
export function addMember(
  orgId: string,
  payload: { email: string; role: OrganizationRole },
): Promise<{ member: OrganizationMember }> {
  return apiRequest<{ member: OrganizationMember }>(`/organizations/${orgId}/members/`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

/**
 * Actualiza el rol RBAC de un miembro.
 */
export function updateMemberRole(
  orgId: string,
  memberId: string,
  role: OrganizationRole,
): Promise<{ member: OrganizationMember }> {
  return apiRequest<{ member: OrganizationMember }>(
    `/organizations/${orgId}/members/${memberId}/`,
    {
      method: "PATCH",
      body: JSON.stringify({ role }),
    },
  );
}

/**
 * Remueve a un miembro de la organización.
 */
export function removeMember(orgId: string, memberId: string): Promise<void> {
  return apiRequest<void>(`/organizations/${orgId}/members/${memberId}/`, {
    method: "DELETE",
  });
}
