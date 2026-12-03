import { Building2, Plus } from "lucide-react";
import { useAuth } from "@/app/AuthContext";

/**
 * Selector de organización activa en la barra superior de NexoFlow.
 */
export function OrganizationSwitcher({ onCreateClick }: { onCreateClick?: () => void }) {
  const { organizations, activeOrgId, setActiveOrgId } = useAuth();

  if (organizations.length === 0) {
    return null;
  }

  return (
    <div className="flex items-center gap-2">
      <div className="flex items-center gap-2 rounded-lg border border-slate-800 bg-slate-900 px-2.5 py-1.5">
        <Building2 className="h-4 w-4 text-indigo-400" aria-hidden="true" />
        <label htmlFor="org-switcher" className="sr-only">
          Organización activa
        </label>
        <select
          id="org-switcher"
          value={activeOrgId ?? ""}
          onChange={(e) => setActiveOrgId(e.target.value)}
          className="bg-transparent text-xs font-medium text-slate-200 focus:outline-none"
        >
          {organizations.map((org) => (
            <option
              key={org.organization_id}
              value={org.organization_id}
              className="bg-slate-900 text-slate-100"
            >
              {org.name} ({org.role})
            </option>
          ))}
        </select>
      </div>
      {onCreateClick && (
        <button
          type="button"
          onClick={onCreateClick}
          title="Crear nueva organización"
          aria-label="Crear nueva organización"
          className="flex h-8 w-8 items-center justify-center rounded-lg border border-slate-800 bg-slate-900 text-slate-300 transition hover:border-slate-700 hover:bg-slate-800 hover:text-white"
        >
          <Plus className="h-4 w-4" aria-hidden="true" />
        </button>
      )}
    </div>
  );
}
