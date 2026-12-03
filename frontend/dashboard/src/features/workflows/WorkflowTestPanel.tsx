import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FlaskConical, Play, Plus, Trash2, X } from "lucide-react";
import { Button } from "@/components/Button";
import { ErrorAlert } from "@/components/FeedbackStates";
import { Input } from "@/components/Input";
import { StatusBadge } from "@/components/StatusBadge";
import { ApiError } from "@/lib/apiClient";
import {
  createWorkflowTest,
  deleteWorkflowTest,
  fetchWorkflowTestRuns,
  fetchWorkflowTests,
  runWorkflowTests,
  updateWorkflow,
} from "@/services/workflowService";
import type {
  WorkflowAssertionItem,
  WorkflowSummary,
  WorkflowTestSuiteSummary,
} from "@/types/workflow";

interface WorkflowTestPanelProps {
  orgId: string;
  workflow: WorkflowSummary;
  onClose: () => void;
}

const OPERATORS: Array<{ value: WorkflowAssertionItem["operator"]; label: string }> = [
  { value: "eq", label: "Igual (eq)" },
  { value: "neq", label: "Distinto (neq)" },
  { value: "contains", label: "Contiene" },
  { value: "gt", label: "Mayor que (>)" },
  { value: "gte", label: "Mayor o igual (>=)" },
  { value: "lt", label: "Menor que (<)" },
  { value: "lte", label: "Menor o igual (<=)" },
  { value: "exists", label: "Existe" },
  { value: "not_exists", label: "No existe" },
];

/**
 * Panel de pruebas unitarias declarativas (sandbox) y gate de activación para workflows.
 */
export function WorkflowTestPanel({ orgId, workflow, onClose }: WorkflowTestPanelProps) {
  const queryClient = useQueryClient();
  const [name, setName] = useState("");
  const [triggerText, setTriggerText] = useState('{"amount": 1500}');
  const [mocksText, setMocksText] = useState("{}");
  const [assertPath, setAssertPath] = useState("status");
  const [assertOp, setAssertOp] = useState<WorkflowAssertionItem["operator"]>("eq");
  const [assertExpected, setAssertExpected] = useState("completed");
  const [suiteSummary, setSuiteSummary] = useState<WorkflowTestSuiteSummary | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const testsQuery = useQuery({
    queryKey: ["workflow", orgId, workflow.id, "tests"],
    queryFn: () => fetchWorkflowTests(orgId, workflow.id),
  });

  const runsQuery = useQuery({
    queryKey: ["workflow", orgId, workflow.id, "test-runs"],
    queryFn: () => fetchWorkflowTestRuns(orgId, workflow.id),
  });

  const toggleGateMutation = useMutation({
    mutationFn: (requireTests: boolean) =>
      updateWorkflow(orgId, workflow.id, { require_passing_tests_to_activate: requireTests }),
    onSuccess: async () => {
      setErrorMsg(null);
      await queryClient.invalidateQueries({ queryKey: ["workflow", orgId, workflow.id] });
    },
    onError: (err) => {
      setErrorMsg(err instanceof ApiError ? err.message : "No se pudo actualizar el gate.");
    },
  });

  const createMutation = useMutation({
    mutationFn: () => {
      let triggerParsed: Record<string, unknown>;
      let mocksParsed: Record<string, unknown>;
      try {
        triggerParsed = JSON.parse(triggerText || "{}") as Record<string, unknown>;
        mocksParsed = JSON.parse(mocksText || "{}") as Record<string, unknown>;
      } catch {
        throw new Error("El payload o mocks deben ser JSON válido.");
      }
      const assertion: WorkflowAssertionItem =
        assertOp === "exists" || assertOp === "not_exists"
          ? { path: assertPath.trim(), operator: assertOp }
          : { path: assertPath.trim(), operator: assertOp, expected: assertExpected };
      return createWorkflowTest(orgId, workflow.id, {
        name: name.trim(),
        trigger_payload_json: triggerParsed,
        node_mocks_json: mocksParsed,
        assertions_json: [assertion],
      });
    },
    onSuccess: async () => {
      setErrorMsg(null);
      setName("");
      await queryClient.invalidateQueries({ queryKey: ["workflow", orgId, workflow.id, "tests"] });
    },
    onError: (err) => {
      setErrorMsg(err instanceof Error ? err.message : "No se pudo guardar el caso de prueba.");
    },
  });

  const runSuiteMutation = useMutation({
    mutationFn: (testCaseId?: string) =>
      runWorkflowTests(orgId, workflow.id, { test_case_id: testCaseId }),
    onSuccess: async (res) => {
      setErrorMsg(null);
      setSuiteSummary(res);
      await queryClient.invalidateQueries({
        queryKey: ["workflow", orgId, workflow.id, "test-runs"],
      });
    },
    onError: (err) => {
      setErrorMsg(err instanceof ApiError ? err.message : "No se pudo ejecutar la suite.");
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (testCaseId: string) => deleteWorkflowTest(orgId, workflow.id, testCaseId),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["workflow", orgId, workflow.id, "tests"] });
    },
  });

  const requireTests = Boolean(workflow.require_passing_tests_to_activate);
  const cases = testsQuery.data?.test_cases ?? [];
  const recentRuns = suiteSummary?.runs ?? runsQuery.data?.runs ?? [];

  return (
    <div className="rounded-xl border border-white/[0.08] bg-[#121215]/90 p-4 text-xs">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="flex items-center gap-1.5 text-sm font-semibold text-white">
            <FlaskConical className="h-4 w-4 text-orange-400" aria-hidden="true" />
            Tests Unitarios del Workflow (Sandbox)
          </h2>
          <p className="text-zinc-400">
            Ejecuta casos declarativos con mocks y aserciones sin llamadas externas reales.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button
            variant={requireTests ? "primary" : "secondary"}
            onClick={() => toggleGateMutation.mutate(!requireTests)}
            loading={toggleGateMutation.isPending}
          >
            {requireTests
              ? "Gate activación: Obligatorio"
              : "Requerir tests aprobados para activar"}
          </Button>
          <Button
            onClick={() => runSuiteMutation.mutate(undefined)}
            loading={runSuiteMutation.isPending}
            disabled={cases.length === 0}
          >
            <Play className="h-3.5 w-3.5" aria-hidden="true" />
            Ejecutar Suite
          </Button>
          <button
            type="button"
            aria-label="Cerrar panel tests"
            onClick={onClose}
            className="rounded-md p-1 text-zinc-400 hover:bg-white/[0.08] hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      </div>

      {errorMsg && (
        <div className="mb-3">
          <ErrorAlert message={errorMsg} />
        </div>
      )}

      {suiteSummary && (
        <div
          role="status"
          className={`mb-3 rounded-lg border px-3 py-2 ${
            suiteSummary.all_passed
              ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-200"
              : "border-red-500/30 bg-red-500/10 text-red-200"
          }`}
        >
          Suite v{suiteSummary.version_number}: {suiteSummary.passed_count}/{suiteSummary.total}{" "}
          aprobados ({suiteSummary.failed_count} fallidos).
        </div>
      )}

      <div className="grid gap-3 md:grid-cols-3">
        <Input
          label="Nombre del caso"
          placeholder="Monto alto aprueba flujo"
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <Input
          label="Trigger Payload (JSON)"
          value={triggerText}
          onChange={(e) => setTriggerText(e.target.value)}
        />
        <Input
          label="Mocks de nodos (JSON)"
          value={mocksText}
          onChange={(e) => setMocksText(e.target.value)}
        />
      </div>

      <div className="mt-3 grid gap-3 md:grid-cols-4">
        <Input
          label="Ruta de aserción"
          placeholder="status"
          value={assertPath}
          onChange={(e) => setAssertPath(e.target.value)}
        />
        <div className="space-y-1.5">
          <label className="block text-xs font-medium text-zinc-300">Operador</label>
          <select
            value={assertOp}
            onChange={(e) => setAssertOp(e.target.value as WorkflowAssertionItem["operator"])}
            className="w-full rounded-lg border border-white/15 bg-[#0B0B0D] px-3 py-2 text-xs text-white"
          >
            {OPERATORS.map((op) => (
              <option key={op.value} value={op.value}>
                {op.label}
              </option>
            ))}
          </select>
        </div>
        <Input
          label="Valor esperado"
          placeholder="completed"
          value={assertExpected}
          onChange={(e) => setAssertExpected(e.target.value)}
          disabled={assertOp === "exists" || assertOp === "not_exists"}
        />
        <div className="flex items-end">
          <Button
            onClick={() => createMutation.mutate()}
            loading={createMutation.isPending}
            disabled={!name.trim() || !assertPath.trim()}
          >
            <Plus className="h-3.5 w-3.5" aria-hidden="true" />
            Guardar caso
          </Button>
        </div>
      </div>

      <div className="mt-4 grid gap-4 md:grid-cols-2">
        <div className="space-y-2">
          <p className="font-medium text-zinc-300">Casos configurados ({cases.length})</p>
          {cases.map((tc) => (
            <div
              key={tc.id}
              className="flex items-center justify-between gap-2 rounded-lg border border-white/[0.08] bg-[#0B0B0D]/60 px-3 py-2"
            >
              <div>
                <p className="font-medium text-white">{tc.name}</p>
                <p className="font-mono text-[11px] text-zinc-400">
                  {tc.assertions_json.length} aserción(es)
                </p>
              </div>
              <div className="flex items-center gap-2">
                <Button variant="secondary" onClick={() => runSuiteMutation.mutate(tc.id)}>
                  Ejecutar
                </Button>
                <Button
                  variant="danger"
                  aria-label={`Eliminar caso ${tc.name}`}
                  onClick={() => deleteMutation.mutate(tc.id)}
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </Button>
              </div>
            </div>
          ))}
        </div>

        <div className="space-y-2">
          <p className="font-medium text-zinc-300">Resultados recientes</p>
          {recentRuns.slice(0, 5).map((run) => (
            <div
              key={run.id}
              className="flex items-center justify-between gap-2 rounded-lg border border-white/[0.08] bg-[#0B0B0D]/60 px-3 py-2"
            >
              <div>
                <p className="font-medium text-white">
                  {run.test_case_name ?? "Caso"} (v{run.version_number})
                </p>
                <p className="text-[11px] text-zinc-400">
                  {run.final_status} · {run.duration_ms} ms
                </p>
              </div>
              <StatusBadge
                status={run.passed ? "ok" : "error"}
                label={run.passed ? "Aprobado" : "Fallido"}
              />
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
