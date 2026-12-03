import { useState } from "react";
import { History, Plus, Sliders, Trash2, Variable } from "lucide-react";
import { Button } from "@/components/Button";
import { Input } from "@/components/Input";
import type { WorkflowFlowNode } from "@/features/workflows/WorkflowNodeCard";
import type { NodeTypeCatalogItem, WorkflowVariable, WorkflowVersion } from "@/types/workflow";

type InspectorTab = "node" | "variables" | "history";

interface NodeInspectorPanelProps {
  selectedNode: WorkflowFlowNode | null;
  catalogMap: Record<string, NodeTypeCatalogItem>;
  variables: WorkflowVariable[];
  versions: WorkflowVersion[];
  onUpdateNode: (nodeId: string, label: string, config: Record<string, unknown>) => void;
  onDeleteNode: (nodeId: string) => void;
  onUpdateVariables: (variables: WorkflowVariable[]) => void;
  onLoadVersion: (version: WorkflowVersion) => void;
}

/**
 * Panel lateral del Flow Builder para editar nodos, variables e historial inmutable.
 */
export function NodeInspectorPanel({
  selectedNode,
  catalogMap,
  variables,
  versions,
  onUpdateNode,
  onDeleteNode,
  onUpdateVariables,
  onLoadVersion,
}: NodeInspectorPanelProps) {
  const [tab, setTab] = useState<InspectorTab>("node");
  const [newVarName, setNewVarName] = useState("");
  const [newVarDefault, setNewVarDefault] = useState("");

  const catalogItem = selectedNode ? catalogMap[selectedNode.data.nodeType] : undefined;

  function handleConfigChange(key: string, value: unknown) {
    if (!selectedNode) return;
    onUpdateNode(selectedNode.id, selectedNode.data.label, {
      ...selectedNode.data.config,
      [key]: value,
    });
  }

  function handleAddVariable() {
    const clean = newVarName.trim();
    if (!clean || variables.some((v) => v.name === clean)) return;
    onUpdateVariables([...variables, { name: clean, type: "string", default: newVarDefault }]);
    setNewVarName("");
    setNewVarDefault("");
  }

  return (
    <aside className="flex h-full flex-col rounded-xl border border-white/[0.08] bg-[#121215]/70">
      <div className="grid grid-cols-3 border-b border-white/[0.08] text-xs font-medium">
        <button
          type="button"
          onClick={() => setTab("node")}
          className={`flex items-center justify-center gap-1.5 py-3 transition ${
            tab === "node"
              ? "border-b-2 border-orange-400 text-white"
              : "text-zinc-400 hover:text-zinc-200"
          }`}
        >
          <Sliders className="h-3.5 w-3.5" />
          Nodo
        </button>
        <button
          type="button"
          onClick={() => setTab("variables")}
          className={`flex items-center justify-center gap-1.5 py-3 transition ${
            tab === "variables"
              ? "border-b-2 border-orange-400 text-white"
              : "text-zinc-400 hover:text-zinc-200"
          }`}
        >
          <Variable className="h-3.5 w-3.5" />
          Variables
        </button>
        <button
          type="button"
          onClick={() => setTab("history")}
          className={`flex items-center justify-center gap-1.5 py-3 transition ${
            tab === "history"
              ? "border-b-2 border-orange-400 text-white"
              : "text-zinc-400 hover:text-zinc-200"
          }`}
        >
          <History className="h-3.5 w-3.5" />
          Historial
        </button>
      </div>

      <div className="flex-1 space-y-4 overflow-y-auto p-4">
        {tab === "node" &&
          (selectedNode ? (
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <span className="rounded bg-orange-500/15 px-2 py-0.5 text-[11px] font-medium text-orange-300">
                  {catalogItem?.label ?? selectedNode.data.nodeType}
                </span>
                <Button
                  variant="danger"
                  onClick={() => onDeleteNode(selectedNode.id)}
                  aria-label="Eliminar nodo seleccionado"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </Button>
              </div>

              <Input
                label="Etiqueta del nodo"
                value={selectedNode.data.label}
                onChange={(e) =>
                  onUpdateNode(selectedNode.id, e.target.value, selectedNode.data.config)
                }
              />

              <div className="space-y-3 border-t border-white/[0.08] pt-3">
                <p className="text-xs font-medium text-zinc-300">Parámetros</p>
                {Object.entries(selectedNode.data.config).map(([key, value]) => {
                  if (typeof value === "boolean") {
                    return (
                      <label
                        key={key}
                        className="flex items-center justify-between rounded-lg border border-white/[0.08] bg-[#0B0B0D]/60 px-3 py-2 text-xs text-zinc-200"
                      >
                        <span>{key}</span>
                        <input
                          type="checkbox"
                          checked={value}
                          onChange={(e) => handleConfigChange(key, e.target.checked)}
                        />
                      </label>
                    );
                  }
                  if (typeof value === "number") {
                    return (
                      <Input
                        key={key}
                        label={key}
                        type="number"
                        value={String(value)}
                        onChange={(e) => handleConfigChange(key, Number(e.target.value) || 0)}
                      />
                    );
                  }
                  if (typeof value === "string") {
                    return (
                      <Input
                        key={key}
                        label={key}
                        value={value}
                        onChange={(e) => handleConfigChange(key, e.target.value)}
                      />
                    );
                  }
                  return (
                    <div key={key} className="text-xs text-zinc-400">
                      <span className="font-medium text-zinc-300">{key}:</span>{" "}
                      <code>{JSON.stringify(value)}</code>
                    </div>
                  );
                })}
              </div>

              {catalogItem && (
                <div className="space-y-1 rounded-lg border border-white/[0.08] bg-[#0B0B0D]/60 p-3 text-[11px] text-zinc-400">
                  <p>
                    <strong className="text-zinc-300">Entrada:</strong>{" "}
                    {catalogItem.input_contract.fields.join(", ") || "ninguna"}
                  </p>
                  <p>
                    <strong className="text-zinc-300">Salida:</strong>{" "}
                    {catalogItem.output_contract.fields.join(", ") || "ninguna"}
                  </p>
                </div>
              )}
            </div>
          ) : (
            <p className="text-xs text-zinc-400">
              Selecciona un nodo en el lienzo para editar su etiqueta, parámetros y contratos.
            </p>
          ))}

        {tab === "variables" && (
          <div className="space-y-4">
            <div className="space-y-2">
              <Input
                label="Nombre de variable"
                placeholder="customer_email"
                value={newVarName}
                onChange={(e) => setNewVarName(e.target.value)}
              />
              <Input
                label="Valor por defecto"
                placeholder="opcional"
                value={newVarDefault}
                onChange={(e) => setNewVarDefault(e.target.value)}
              />
              <Button variant="secondary" onClick={handleAddVariable} className="w-full">
                <Plus className="h-3.5 w-3.5" />
                Agregar variable
              </Button>
            </div>

            <ul className="space-y-2">
              {variables.map((v) => (
                <li
                  key={v.name}
                  className="flex items-center justify-between rounded-lg border border-white/[0.08] bg-[#0B0B0D]/60 px-3 py-2 text-xs"
                >
                  <div>
                    <p className="font-medium text-zinc-200">{v.name}</p>
                    <p className="text-zinc-400">default: {v.default || "—"}</p>
                  </div>
                  <button
                    type="button"
                    aria-label={`Eliminar variable ${v.name}`}
                    onClick={() =>
                      onUpdateVariables(variables.filter((item) => item.name !== v.name))
                    }
                    className="text-zinc-400 hover:text-rose-400"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}

        {tab === "history" && (
          <ul className="space-y-2">
            {versions.map((ver) => (
              <li
                key={ver.id}
                className="space-y-2 rounded-lg border border-white/[0.08] bg-[#0B0B0D]/60 p-3 text-xs"
              >
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-white">v{ver.version_number}</span>
                  <span className={ver.is_valid ? "text-emerald-400" : "text-amber-400"}>
                    {ver.is_valid ? "Válida" : "Con errores"}
                  </span>
                </div>
                <p className="text-zinc-400">{ver.changelog || "Sin nota"}</p>
                <Button variant="ghost" onClick={() => onLoadVersion(ver)} className="w-full">
                  Cargar en lienzo
                </Button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </aside>
  );
}
