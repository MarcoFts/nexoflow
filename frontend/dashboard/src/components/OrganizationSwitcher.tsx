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
      <div className="flex items-center gap-2 rounded-md border border-white/10 bg-[#18181C] px-2.5 py-1.5">
        <Building2 className="h-3.5 w-3.5 text-orange-400" aria-hidden="true" />
        <label htmlFor="org-switcher" className="sr-only">
          Organización activa
        </label>
        <select
          id="org-switcher"
          value={activeOrgId ?? ""}
          onChange={(e) => setActiveOrgId(e.target.value)}
          className="bg-transparent text-xs font-medium text-zinc-200 focus:outline-none"
        >
          {organizations.map((org) => (
            <option
              key={org.organization_id}
              value={org.organization_id}
              className="bg-[#18181C] text-zinc-100"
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
          className="flex h-8 w-8 items-center justify-center rounded-md border border-white/10 bg-[#18181C] text-zinc-300 transition hover:border-white/20 hover:bg-[#202026] hover:text-white"
        >
          <Plus className="h-4 w-4" aria-hidden="true" />
        </button>
      )}
    </div>
  );
}
