import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, FlaskConical, Sparkles, Wand2, X } from "lucide-react";
import { Button } from "@/components/Button";
import { ErrorAlert } from "@/components/FeedbackStates";
import { ApiError } from "@/lib/apiClient";
import { generateWorkflowWithCopilot } from "@/services/intelligenceService";
import { createWorkflowTest } from "@/services/workflowService";
import type { CopilotGenerateWorkflowResponse } from "@/types/intelligence";
import type { WorkflowGraphDefinition, WorkflowValidationResult } from "@/types/workflow";

interface FlowCopilotPanelProps {
  orgId: string;
  workflowId: string;
  onApplyDefinition: (
    definition: WorkflowGraphDefinition,
    validation: WorkflowValidationResult,
  ) => void;
  onClose: () => void;
}

const EXAMPLE_PROMPTS = [
  "Recibe webhook de factura, extrae datos con IA, si monto > 5000 pide aprobación con quórum de 2 y envía correo",
  "Programado diario: normaliza datos de clientes, consulta API externa y notifica por correo",
  "Recibe webhook urgente, clasifica con IA y envía webhook saliente firmado",
];

/**
 * Panel lateral/superior de AI Flow Copilot para generar DAGs validados desde lenguaje natural.
 */
export function FlowCopilotPanel({
  orgId,
  workflowId,
  onApplyDefinition,
  onClose,
}: FlowCopilotPanelProps) {
  const queryClient = useQueryClient();
  const [prompt, setPrompt] = useState("");
  const [generated, setGenerated] = useState<CopilotGenerateWorkflowResponse | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [testsSavedMsg, setTestsSavedMsg] = useState<string | null>(null);

  const generateMutation = useMutation({
    mutationFn: () => generateWorkflowWithCopilot(orgId, { prompt: prompt.trim() }),
    onSuccess: (res) => {
      setErrorMsg(null);
      setTestsSavedMsg(null);
      setGenerated(res);
    },
    onError: (err) => {
      setErrorMsg(
        err instanceof ApiError ? err.message : "No se pudo generar el flujo con AI Copilot.",
      );
    },
  });

  const saveTestsMutation = useMutation({
    mutationFn: async () => {
      if (!generated) return 0;
      const tests = generated.workflow_draft.suggested_test_cases;
      for (const tc of tests) {
        await createWorkflowTest(orgId, workflowId, {
          name: tc.name,
          description: tc.description,
          trigger_payload_json: tc.input_payload,
          node_mocks_json: tc.mock_responses,
          assertions_json: tc.assertions,
        });
      }
      return tests.length;
    },
    onSuccess: async (count) => {
      setErrorMsg(null);
      setTestsSavedMsg(`${count} caso(s) de prueba guardados en el sandbox del workflow.`);
      await queryClient.invalidateQueries({ queryKey: ["workflow", orgId, workflowId, "tests"] });
    },
    onError: (err) => {
      setErrorMsg(
        err instanceof ApiError ? err.message : "No se pudieron crear los tests sugeridos.",
      );
    },
  });

  return (
    <div className="rounded-xl border border-orange-500/25 bg-[#121215]/95 p-4 text-xs">
      <div className="mb-3 flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Sparkles className="h-4 w-4 text-orange-400" />
          <div>
            <h2 className="text-sm font-semibold text-white">AI Flow Copilot (Prompt-to-DAG)</h2>
            <p className="text-zinc-400">
              Describe tu automatización en español y genera un grafo DAG validado con tests
              sandbox.
            </p>
          </div>
        </div>
        <button
          type="button"
          aria-label="Cerrar AI Flow Copilot"
          onClick={onClose}
          className="rounded-md p-1 text-zinc-400 hover:bg-white/[0.08] hover:text-white"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {errorMsg && <ErrorAlert title="AI Flow Copilot" message={errorMsg} />}

      <div className="space-y-3">
        <div>
          <label
            htmlFor="copilot-prompt-input"
            className="mb-1.5 block text-xs font-medium text-zinc-300"
          >
            Describe el workflow que deseas construir
          </label>
          <textarea
            id="copilot-prompt-input"
            rows={3}
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder="Ej: Recibe webhook de factura, extrae datos con IA, si monto > 5000 pide aprobación con quórum de 2 y envía correo"
            className="w-full rounded-lg border border-white/15 bg-[#0B0B0D] px-3 py-2 text-xs text-white placeholder:text-zinc-500 focus:border-orange-500/60 focus:outline-none"
          />
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <span className="text-[11px] text-zinc-500">Ejemplos:</span>
          {EXAMPLE_PROMPTS.map((sample, idx) => (
            <button
              key={sample}
              type="button"
              onClick={() => setPrompt(sample)}
              className="rounded-md border border-white/[0.08] bg-[#0B0B0D]/70 px-2 py-1 text-[11px] text-zinc-300 transition hover:border-orange-500/40 hover:text-orange-200"
            >
              Ejemplo {idx + 1}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            onClick={() => generateMutation.mutate()}
            loading={generateMutation.isPending}
            disabled={prompt.trim().length < 8}
          >
            <Wand2 className="h-3.5 w-3.5" />
            Generar flujo con IA
          </Button>
        </div>

        {generated && (
          <div className="space-y-3 rounded-lg border border-emerald-500/25 bg-[#0B0B0D]/80 p-3.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <p className="font-semibold text-white">{generated.workflow_draft.name}</p>
                <p className="mt-0.5 text-zinc-400">{generated.workflow_draft.rationale}</p>
              </div>
              <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/40 bg-emerald-500/15 px-2.5 py-0.5 text-[11px] font-medium text-emerald-200">
                <CheckCircle2 className="h-3.5 w-3.5" />
                Grafo DAG válido ({generated.workflow_draft.definition.nodes.length} nodos ·{" "}
                {generated.workflow_draft.definition.edges.length} aristas)
              </span>
            </div>

            <div className="flex flex-wrap items-center gap-2 text-[11px] text-zinc-400">
              <span>Modelo: {generated.usage.model_name}</span>
              <span>·</span>
              <span>Tokens: {generated.usage.total_tokens}</span>
              <span>·</span>
              <span>Tests sugeridos: {generated.workflow_draft.suggested_test_cases.length}</span>
            </div>

            {testsSavedMsg && (
              <p className="rounded border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-1.5 text-[11px] text-emerald-200">
                {testsSavedMsg}
              </p>
            )}

            <div className="flex flex-wrap gap-2">
              <Button
                onClick={() =>
                  onApplyDefinition(generated.workflow_draft.definition, generated.validation)
                }
              >
                <Sparkles className="h-3.5 w-3.5" />
                Aplicar al canvas
              </Button>
              {generated.workflow_draft.suggested_test_cases.length > 0 && (
                <Button
                  variant="secondary"
                  onClick={() => saveTestsMutation.mutate()}
                  loading={saveTestsMutation.isPending}
                >
                  <FlaskConical className="h-3.5 w-3.5" />
                  Crear tests sugeridos ({generated.workflow_draft.suggested_test_cases.length})
                </Button>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
