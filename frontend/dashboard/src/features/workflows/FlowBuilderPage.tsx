import { useCallback, useMemo, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  addEdge,
  Background,
  Controls,
  MiniMap,
  ReactFlow,
  useEdgesState,
  useNodesState,
  type Connection,
  type Edge,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import {
  ArrowLeft,
  CalendarClock,
  CheckCircle2,
  FlaskConical,
  GitCompare,
  Play,
  Plus,
  Radio,
  Rocket,
  Save,
  ShieldCheck,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import { Link, useParams } from "react-router";
import { useAuth } from "@/app/AuthContext";
import { Button } from "@/components/Button";
import { ErrorAlert, LoadingSkeleton } from "@/components/FeedbackStates";
import { Input } from "@/components/Input";
import { StatusBadge } from "@/components/StatusBadge";
import { FlowCopilotPanel } from "@/features/workflows/FlowCopilotPanel";
import { NodeInspectorPanel } from "@/features/workflows/NodeInspectorPanel";
import { WorkflowNodeCard, type WorkflowFlowNode } from "@/features/workflows/WorkflowNodeCard";
import { WorkflowTestPanel } from "@/features/workflows/WorkflowTestPanel";
import { useExecutionStream } from "@/hooks/useExecutionStream";
import { ApiError } from "@/lib/apiClient";
import { executeWorkflow } from "@/services/executionService";
import {
  configureWorkflowShadow,
  createWorkflowSchedule,
  deleteWorkflowSchedule,
  fetchNodeTypeCatalog,
  fetchWorkflowDetail,
  fetchWorkflowSchedules,
  fetchWorkflowShadowReport,
  fetchWorkflowVersions,
  promoteWorkflowShadow,
  saveWorkflowVersion,
  updateWorkflow,
  updateWorkflowSchedule,
  validateWorkflowGraph,
} from "@/services/workflowService";
import type {
  NodeTypeCatalogItem,
  WorkflowGraphDefinition,
  WorkflowSummary,
  WorkflowValidationResult,
  WorkflowVariable,
  WorkflowVersion,
} from "@/types/workflow";

const NODE_TYPES = {
  workflowNode: WorkflowNodeCard,
};

function toFlowElements(
  definition: WorkflowGraphDefinition,
  catalogMap: Record<string, NodeTypeCatalogItem>,
): { nodes: WorkflowFlowNode[]; edges: Edge[] } {
  const nodes: WorkflowFlowNode[] = definition.nodes.map((node) => ({
    id: node.id,
    type: "workflowNode",
    position: node.position ?? { x: 120, y: 120 },
    data: {
      label: node.label,
      nodeType: node.type,
      category: catalogMap[node.type]?.category ?? node.type,
      config: node.config ?? {},
    },
  }));
  const edges: Edge[] = definition.edges.map((edge) => ({
    id: edge.id,
    source: edge.source,
    target: edge.target,
    label: edge.label || undefined,
  }));
  return { nodes, edges };
}

function fromFlowElements(
  nodes: WorkflowFlowNode[],
  edges: Edge[],
  variables: WorkflowVariable[],
): WorkflowGraphDefinition {
  return {
    variables,
    nodes: nodes.map((n) => ({
      id: n.id,
      type: n.data.nodeType,
      label: n.data.label,
      position: { x: Math.round(n.position.x), y: Math.round(n.position.y) },
      config: n.data.config,
    })),
    edges: edges.map((e) => ({
      id: e.id,
      source: e.source,
      target: e.target,
      label: typeof e.label === "string" ? e.label : "",
    })),
  };
}

interface FlowBuilderCanvasProps {
  orgId: string;
  workflow: WorkflowSummary;
  initialDefinition: WorkflowGraphDefinition;
  nodeCatalog: NodeTypeCatalogItem[];
  catalogMap: Record<string, NodeTypeCatalogItem>;
  versions: WorkflowVersion[];
}

function FlowBuilderCanvas({
  orgId,
  workflow,
  initialDefinition,
  nodeCatalog,
  catalogMap,
  versions,
}: FlowBuilderCanvasProps) {
  const queryClient = useQueryClient();
  const initialElements = useMemo(
    () => toFlowElements(initialDefinition, catalogMap),
    [initialDefinition, catalogMap],
  );

  const [nodes, setNodes, onNodesChange] = useNodesState<WorkflowFlowNode>(initialElements.nodes);
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>(initialElements.edges);
  const [variables, setVariables] = useState<WorkflowVariable[]>(initialDefinition.variables ?? []);
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [changelog, setChangelog] = useState("");
  const [validationResult, setValidationResult] = useState<WorkflowValidationResult | null>(null);
  const [executionMessage, setExecutionMessage] = useState<string | null>(null);
  const [liveExecutionId, setLiveExecutionId] = useState<string | null>(null);
  const [schedulePanelOpen, setSchedulePanelOpen] = useState(false);
  const [schedName, setSchedName] = useState("");
  const [schedCron, setSchedCron] = useState("*/15 * * * *");
  const [schedTz, setSchedTz] = useState("America/Santiago");
  const [shadowPanelOpen, setShadowPanelOpen] = useState(false);
  const [testsPanelOpen, setTestsPanelOpen] = useState(false);
  const [copilotPanelOpen, setCopilotPanelOpen] = useState(false);
  const [shadowVerId, setShadowVerId] = useState<string>(workflow.shadow_version_id ?? "");
  const [shadowRate, setShadowRate] = useState<string>(String(workflow.shadow_sample_rate ?? 0));
  const [actionError, setActionError] = useState<string | null>(null);
  const seqRef = useRef(initialElements.nodes.length + initialElements.edges.length + 1);

  const {
    nodeStates,
    executionStatus: liveStatus,
    isStreaming,
  } = useExecutionStream(orgId, liveExecutionId);

  const schedulesQuery = useQuery({
    queryKey: ["organizations", orgId, "workflows", workflow.id, "schedules"],
    queryFn: () => fetchWorkflowSchedules(orgId, workflow.id),
    enabled: schedulePanelOpen,
  });

  const createScheduleMutation = useMutation({
    mutationFn: () =>
      createWorkflowSchedule(orgId, workflow.id, {
        name: schedName.trim(),
        cron_expression: schedCron.trim(),
        timezone_name: schedTz.trim() || "UTC",
      }),
    onSuccess: async () => {
      setActionError(null);
      setSchedName("");
      await queryClient.invalidateQueries({
        queryKey: ["organizations", orgId, "workflows"],
      });
    },
    onError: (err) => {
      setActionError(err instanceof ApiError ? err.message : "No se pudo crear la programación.");
    },
  });

  const toggleScheduleMutation = useMutation({
    mutationFn: ({ id, isActive }: { id: string; isActive: boolean }) =>
      updateWorkflowSchedule(orgId, workflow.id, id, { is_active: isActive }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: ["organizations", orgId, "workflows"],
      });
    },
  });

  const deleteScheduleMutation = useMutation({
    mutationFn: (id: string) => deleteWorkflowSchedule(orgId, workflow.id, id),
    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: ["organizations", orgId, "workflows"],
      });
    },
  });

  const shadowReportQuery = useQuery({
    queryKey: ["organizations", orgId, "workflows", workflow.id, "shadow-report"],
    queryFn: () => fetchWorkflowShadowReport(orgId, workflow.id),
    enabled: shadowPanelOpen,
  });

  const saveShadowMutation = useMutation({
    mutationFn: () =>
      configureWorkflowShadow(orgId, workflow.id, {
        shadow_version_id: shadowVerId || null,
        shadow_sample_rate: Number(shadowRate) || 0,
      }),
    onSuccess: async () => {
      setActionError(null);
      await queryClient.invalidateQueries({
        queryKey: ["organizations", orgId, "workflows"],
      });
    },
    onError: (err) => {
      setActionError(err instanceof ApiError ? err.message : "No se pudo configurar Shadow Mode.");
    },
  });

  const promoteShadowMutation = useMutation({
    mutationFn: () => promoteWorkflowShadow(orgId, workflow.id),
    onSuccess: async () => {
      setActionError(null);
      setShadowVerId("");
      setShadowRate("0");
      await queryClient.invalidateQueries({
        queryKey: ["organizations", orgId, "workflows"],
      });
    },
    onError: (err) => {
      setActionError(
        err instanceof ApiError ? err.message : "No se pudo promover la versión sombra.",
      );
    },
  });

  const validateMutation = useMutation({
    mutationFn: () =>
      validateWorkflowGraph(orgId, workflow.id, fromFlowElements(nodes, edges, variables)),
    onSuccess: (res) => {
      setActionError(null);
      setValidationResult(res);
    },
    onError: (err) => {
      setActionError(err instanceof ApiError ? err.message : "No se pudo validar el flujo.");
    },
  });

  const saveMutation = useMutation({
    mutationFn: () =>
      saveWorkflowVersion(orgId, workflow.id, {
        definition: fromFlowElements(nodes, edges, variables),
        changelog: changelog.trim() || undefined,
      }),
    onSuccess: async (res) => {
      setActionError(null);
      setChangelog("");
      setValidationResult(res.validation);
      await queryClient.invalidateQueries({
        queryKey: ["organizations", orgId, "workflows"],
      });
    },
    onError: (err) => {
      setActionError(err instanceof ApiError ? err.message : "No se pudo guardar la versión.");
    },
  });

  const toggleStatusMutation = useMutation({
    mutationFn: (nextStatus: "active" | "draft") =>
      updateWorkflow(orgId, workflow.id, { status: nextStatus }),
    onSuccess: async () => {
      setActionError(null);
      await queryClient.invalidateQueries({
        queryKey: ["organizations", orgId, "workflows"],
      });
    },
    onError: (err) => {
      setActionError(err instanceof ApiError ? err.message : "No se pudo cambiar el estado.");
    },
  });

  const executeMutation = useMutation({
    mutationFn: () => executeWorkflow(orgId, workflow.id, {}),
    onSuccess: async (res) => {
      setActionError(null);
      setLiveExecutionId(res.execution.id);
      setExecutionMessage(`Ejecución ${res.execution.id} iniciada (${res.execution.status}).`);
      await queryClient.invalidateQueries({
        queryKey: ["organizations", orgId, "executions"],
      });
    },
    onError: (err) => {
      setActionError(err instanceof ApiError ? err.message : "No se pudo ejecutar el workflow.");
    },
  });

  const onConnect = useCallback(
    (connection: Connection) => {
      seqRef.current += 1;
      setEdges((eds) => addEdge({ ...connection, id: `edge-${seqRef.current}` }, eds));
    },
    [setEdges],
  );

  function handleAddNode(item: NodeTypeCatalogItem) {
    seqRef.current += 1;
    const newId = `${item.type}-${seqRef.current}`;
    const newNode: WorkflowFlowNode = {
      id: newId,
      type: "workflowNode",
      position: { x: 180 + (nodes.length % 4) * 60, y: 120 + (nodes.length % 4) * 55 },
      data: {
        label: item.label,
        nodeType: item.type,
        category: item.category,
        config: { ...item.default_config },
      },
    };
    setNodes((curr) => [...curr, newNode]);
    setSelectedNodeId(newId);
  }

  function handleUpdateNode(nodeId: string, label: string, config: Record<string, unknown>) {
    setNodes((curr) =>
      curr.map((n) => (n.id === nodeId ? { ...n, data: { ...n.data, label, config } } : n)),
    );
  }

  function handleDeleteNode(nodeId: string) {
    setNodes((curr) => curr.filter((n) => n.id !== nodeId));
    setEdges((curr) => curr.filter((e) => e.source !== nodeId && e.target !== nodeId));
    setSelectedNodeId(null);
  }

  function handleLoadVersion(ver: WorkflowVersion) {
    const converted = toFlowElements(ver.definition_json, catalogMap);
    setNodes(converted.nodes);
    setEdges(converted.edges);
    setVariables(ver.definition_json.variables ?? []);
    setValidationResult(null);
  }

  const selectedNode = nodes.find((n) => n.id === selectedNodeId) ?? null;

  const nodesWithLiveState = useMemo(
    () =>
      nodes.map((node) => ({
        ...node,
        data: {
          ...node.data,
          liveState: nodeStates[node.id],
        },
      })),
    [nodes, nodeStates],
  );

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-white/[0.08] bg-[#121215]/70 px-4 py-3">
        <div className="flex items-center gap-3">
          <Link
            to="/workflows"
            className="rounded-lg border border-white/[0.08] p-2 text-zinc-300 hover:bg-white/[0.07] hover:text-white"
            aria-label="Volver a workflows"
          >
            <ArrowLeft className="h-4 w-4" />
          </Link>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-lg font-semibold text-white">{workflow.name}</h1>
              <StatusBadge
                status={workflow.status === "active" ? "ok" : "loading"}
                label={`v${workflow.current_version_number} · ${workflow.status}`}
              />
            </div>
            <p className="text-xs text-zinc-400">{workflow.description || workflow.slug}</p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <input
            type="text"
            placeholder="Nota de versión..."
            value={changelog}
            onChange={(e) => setChangelog(e.target.value)}
            className="rounded-lg border border-white/[0.08] bg-[#0B0B0D] px-3 py-1.5 text-xs text-zinc-200 placeholder:text-zinc-500"
          />
          <Button
            variant="secondary"
            onClick={() => validateMutation.mutate()}
            loading={validateMutation.isPending}
          >
            <ShieldCheck className="h-4 w-4" />
            Validar flujo
          </Button>
          <Button onClick={() => saveMutation.mutate()} loading={saveMutation.isPending}>
            <Save className="h-4 w-4" />
            Guardar versión
          </Button>
          <Button
            variant="secondary"
            onClick={() =>
              toggleStatusMutation.mutate(workflow.status === "active" ? "draft" : "active")
            }
            loading={toggleStatusMutation.isPending}
          >
            <Play className="h-4 w-4" />
            {workflow.status === "active" ? "Pasar a borrador" : "Activar"}
          </Button>
          <Button variant="secondary" onClick={() => setSchedulePanelOpen((open) => !open)}>
            <CalendarClock className="h-4 w-4" />
            Programar (Cron)
          </Button>
          <Button variant="secondary" onClick={() => setShadowPanelOpen((open) => !open)}>
            <GitCompare className="h-4 w-4" />
            Shadow Mode
          </Button>
          <Button variant="secondary" onClick={() => setTestsPanelOpen((open) => !open)}>
            <FlaskConical className="h-4 w-4" />
            Tests
          </Button>
          <Button variant="secondary" onClick={() => setCopilotPanelOpen((open) => !open)}>
            <Sparkles className="h-4 w-4" />
            AI Copilot
          </Button>
          <Button
            variant="secondary"
            onClick={() => executeMutation.mutate()}
            loading={executeMutation.isPending}
          >
            <Rocket className="h-4 w-4" />
            Ejecutar
          </Button>
        </div>
      </div>

      {actionError && <ErrorAlert title="Error en Flow Builder" message={actionError} />}
      {executionMessage && (
        <div
          aria-live="polite"
          className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-orange-500/30 bg-orange-500/10 px-4 py-2.5 text-xs text-orange-200"
        >
          <span className="flex items-center gap-2">
            <Radio
              className={`h-3.5 w-3.5 ${isStreaming ? "animate-pulse text-orange-400" : ""}`}
            />
            {executionMessage}
            {liveStatus && <strong className="uppercase">· Live: {liveStatus}</strong>}
          </span>
          <Link to="/executions" className="font-semibold underline hover:text-white">
            Ver en Execution Center
          </Link>
        </div>
      )}

      {copilotPanelOpen && (
        <FlowCopilotPanel
          orgId={orgId}
          workflowId={workflow.id}
          onApplyDefinition={(definition, validation) => {
            const nextElements = toFlowElements(definition, catalogMap);
            setNodes(nextElements.nodes);
            setEdges(nextElements.edges);
            setVariables(definition.variables ?? []);
            setSelectedNodeId(null);
            setValidationResult(validation);
            setChangelog("Generado con AI Flow Copilot");
            seqRef.current += nextElements.nodes.length + nextElements.edges.length + 1;
          }}
          onClose={() => setCopilotPanelOpen(false)}
        />
      )}

      {testsPanelOpen && (
        <WorkflowTestPanel
          orgId={orgId}
          workflow={workflow}
          onClose={() => setTestsPanelOpen(false)}
        />
      )}

      {schedulePanelOpen && (
        <div className="rounded-xl border border-white/[0.08] bg-[#121215]/90 p-4 text-xs">
          <div className="mb-3 flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-white">Programaciones Cron</h2>
              <p className="text-zinc-400">
                Dispara este workflow automáticamente en su zona horaria (solo cuando esté activo).
              </p>
            </div>
            <button
              type="button"
              aria-label="Cerrar panel cron"
              onClick={() => setSchedulePanelOpen(false)}
              className="rounded-md p-1 text-zinc-400 hover:bg-white/[0.08] hover:text-white"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
          <div className="grid gap-3 md:grid-cols-4">
            <Input
              label="Nombre"
              placeholder="Cierre diario"
              value={schedName}
              onChange={(e) => setSchedName(e.target.value)}
            />
            <Input
              label="Expresión Cron (5 campos)"
              placeholder="*/15 * * * *"
              value={schedCron}
              onChange={(e) => setSchedCron(e.target.value)}
            />
            <Input
              label="Zona horaria (IANA)"
              placeholder="America/Santiago"
              value={schedTz}
              onChange={(e) => setSchedTz(e.target.value)}
            />
            <div className="flex items-end">
              <Button
                onClick={() => createScheduleMutation.mutate()}
                loading={createScheduleMutation.isPending}
                disabled={!schedName.trim() || !schedCron.trim()}
              >
                <Plus className="h-3.5 w-3.5" />
                Agregar Cron
              </Button>
            </div>
          </div>

          <div className="mt-3 space-y-2">
            {(schedulesQuery.data?.schedules ?? []).map((sched) => (
              <div
                key={sched.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-white/[0.08] bg-[#0B0B0D]/60 px-3 py-2"
              >
                <div>
                  <span className="font-medium text-white">{sched.name}</span>{" "}
                  <span className="font-mono text-orange-300">{sched.cron_expression}</span>{" "}
                  <span className="text-zinc-400">({sched.timezone_name})</span>
                </div>
                <div className="flex items-center gap-2">
                  <Button
                    variant="secondary"
                    onClick={() =>
                      toggleScheduleMutation.mutate({ id: sched.id, isActive: !sched.is_active })
                    }
                  >
                    {sched.is_active ? "Pausar" : "Activar"}
                  </Button>
                  <Button
                    variant="danger"
                    aria-label={`Eliminar cron ${sched.name}`}
                    onClick={() => deleteScheduleMutation.mutate(sched.id)}
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </Button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {shadowPanelOpen && (
        <div className="rounded-xl border border-white/[0.08] bg-[#121215]/90 p-4 text-xs">
          <div className="mb-3 flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-white">Shadow Mode &amp; A/B Diff</h2>
              <p className="text-zinc-400">
                Ejecuta una versión candidata en paralelo (dry-run en efectos externos) y compara
                salidas contra producción.
              </p>
            </div>
            <button
              type="button"
              aria-label="Cerrar panel shadow"
              onClick={() => setShadowPanelOpen(false)}
              className="rounded-md p-1 text-zinc-400 hover:bg-white/[0.08] hover:text-white"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
          <div className="grid gap-3 md:grid-cols-3">
            <div className="space-y-1.5">
              <label className="block text-xs font-medium text-zinc-300">Versión sombra</label>
              <select
                value={shadowVerId}
                onChange={(e) => setShadowVerId(e.target.value)}
                className="w-full rounded-lg border border-white/15 bg-[#0B0B0D] px-3 py-2 text-xs text-white"
              >
                <option value="">Desactivado</option>
                {versions.map((ver) => (
                  <option key={ver.id} value={ver.id}>
                    v{ver.version_number} · {ver.changelog || "Sin nota"}
                  </option>
                ))}
              </select>
            </div>
            <Input
              label="Muestreo (%)"
              type="number"
              min={0}
              max={100}
              value={shadowRate}
              onChange={(e) => setShadowRate(e.target.value)}
            />
            <div className="flex items-end gap-2">
              <Button
                onClick={() => saveShadowMutation.mutate()}
                loading={saveShadowMutation.isPending}
              >
                Guardar Shadow
              </Button>
              {workflow.shadow_version_id && (
                <Button
                  variant="secondary"
                  onClick={() => promoteShadowMutation.mutate()}
                  loading={promoteShadowMutation.isPending}
                >
                  Promover a producción
                </Button>
              )}
            </div>
          </div>

          {shadowReportQuery.data && (
            <div className="mt-4 space-y-2 rounded-lg border border-white/[0.08] bg-[#0B0B0D]/60 p-3">
              <p className="text-zinc-300">
                Pares comparados: <strong>{shadowReportQuery.data.summary.total_pairs}</strong> ·
                Éxito Live: {shadowReportQuery.data.summary.live_success_rate}% · Éxito Shadow:{" "}
                {shadowReportQuery.data.summary.shadow_success_rate}% · Latencia promedio:{" "}
                {shadowReportQuery.data.summary.live_avg_duration_ms} ms vs{" "}
                {shadowReportQuery.data.summary.shadow_avg_duration_ms} ms
              </p>
              {shadowReportQuery.data.pairs.slice(0, 3).map((pair) => (
                <div
                  key={pair.shadow_execution_id}
                  className="rounded border border-white/[0.06] bg-[#121215] p-2"
                >
                  <span className="text-zinc-300">
                    Live ({pair.live_status}) vs Shadow ({pair.shadow_status}) · Claves distintas:{" "}
                    {pair.changed_keys.length > 0 ? pair.changed_keys.join(", ") : "Ninguna"}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {validationResult && (
        <div
          aria-live="polite"
          className={`rounded-xl border px-4 py-3 text-xs ${
            validationResult.is_valid
              ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-200"
              : "border-rose-500/30 bg-rose-500/10 text-rose-200"
          }`}
        >
          <div className="flex items-center gap-2 font-medium">
            <CheckCircle2 className="h-4 w-4" />
            {validationResult.is_valid
              ? `Grafo DAG válido (${validationResult.topological_order.length} nodos ordenados).`
              : "El grafo presenta errores de validación:"}
          </div>
          {validationResult.errors.length > 0 && (
            <ul className="mt-1 list-disc pl-5">
              {validationResult.errors.map((err) => (
                <li key={err}>{err}</li>
              ))}
            </ul>
          )}
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-[220px_1fr_300px]" style={{ minHeight: "560px" }}>
        <aside className="rounded-xl border border-white/[0.08] bg-[#121215]/70 p-3">
          <p className="mb-2 text-xs font-semibold tracking-wider text-zinc-400 uppercase">
            Nodos ({nodeCatalog.length})
          </p>
          <div className="space-y-1.5">
            {nodeCatalog.map((item) => (
              <button
                key={item.type}
                type="button"
                onClick={() => handleAddNode(item)}
                className="flex w-full items-center justify-between rounded-lg border border-white/[0.08] bg-[#0B0B0D]/60 px-2.5 py-2 text-left text-xs text-zinc-200 transition hover:border-orange-500/50 hover:bg-white/[0.07]"
              >
                <span>{item.label}</span>
                <Plus className="h-3.5 w-3.5 text-orange-400" />
              </button>
            ))}
          </div>
        </aside>

        <div className="h-[560px] overflow-hidden rounded-xl border border-white/[0.08] bg-[#0B0B0D]">
          <ReactFlow
            nodes={nodesWithLiveState}
            edges={edges}
            nodeTypes={NODE_TYPES}
            onNodesChange={onNodesChange}
            onEdgesChange={onEdgesChange}
            onConnect={onConnect}
            onNodeClick={(_, node) => setSelectedNodeId(node.id)}
            onPaneClick={() => setSelectedNodeId(null)}
            fitView
          >
            <Background />
            <Controls />
            <MiniMap />
          </ReactFlow>
        </div>

        <NodeInspectorPanel
          selectedNode={selectedNode}
          catalogMap={catalogMap}
          variables={variables}
          versions={versions}
          onUpdateNode={handleUpdateNode}
          onDeleteNode={handleDeleteNode}
          onUpdateVariables={setVariables}
          onLoadVersion={handleLoadVersion}
        />
      </div>
    </div>
  );
}

/**
 * Editor visual Flow Builder con React Flow, paleta de 10 nodos y versionado inmutable.
 */
export function FlowBuilderPage() {
  const { workflowId } = useParams<{ workflowId: string }>();
  const { activeOrgId } = useAuth();

  const catalogQuery = useQuery({
    queryKey: ["organizations", activeOrgId, "workflows", "node-types"],
    queryFn: () => fetchNodeTypeCatalog(activeOrgId!),
    enabled: Boolean(activeOrgId),
  });

  const detailQuery = useQuery({
    queryKey: ["organizations", activeOrgId, "workflows", workflowId],
    queryFn: () => fetchWorkflowDetail(activeOrgId!, workflowId!),
    enabled: Boolean(activeOrgId && workflowId),
  });

  const versionsQuery = useQuery({
    queryKey: ["organizations", activeOrgId, "workflows", workflowId, "versions"],
    queryFn: () => fetchWorkflowVersions(activeOrgId!, workflowId!),
    enabled: Boolean(activeOrgId && workflowId),
  });

  const catalogMap = useMemo(() => {
    const map: Record<string, NodeTypeCatalogItem> = {};
    for (const item of catalogQuery.data?.node_types ?? []) {
      map[item.type] = item;
    }
    return map;
  }, [catalogQuery.data]);

  if (!activeOrgId || detailQuery.isLoading || catalogQuery.isLoading) {
    return <LoadingSkeleton label="Cargando Flow Builder..." />;
  }

  if (detailQuery.isError || !detailQuery.data) {
    return (
      <ErrorAlert
        message={
          detailQuery.error instanceof ApiError
            ? detailQuery.error.message
            : "No se pudo cargar el workflow."
        }
        onRetry={() => void detailQuery.refetch()}
      />
    );
  }

  const wf = detailQuery.data.workflow;
  const latest = detailQuery.data.latest_version;
  const initialDefinition: WorkflowGraphDefinition = latest?.definition_json ?? {
    variables: [],
    nodes: [],
    edges: [],
  };

  return (
    <FlowBuilderCanvas
      key={`${wf.id}-v${wf.current_version_number}`}
      orgId={activeOrgId}
      workflow={wf}
      initialDefinition={initialDefinition}
      nodeCatalog={catalogQuery.data?.node_types ?? []}
      catalogMap={catalogMap}
      versions={versionsQuery.data?.versions ?? []}
    />
  );
}
