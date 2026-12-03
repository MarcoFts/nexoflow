import { Handle, Position, type Node, type NodeProps } from "@xyflow/react";
import {
  Bot,
  CheckSquare,
  Clock,
  Flag,
  GitBranch,
  Globe,
  Mail,
  Play,
  Sliders,
  Webhook,
} from "lucide-react";
import type { WorkflowNodeType } from "@/types/workflow";

export interface WorkflowCanvasNodeData extends Record<string, unknown> {
  label: string;
  nodeType: WorkflowNodeType;
  category: string;
  config: Record<string, unknown>;
}

export type WorkflowFlowNode = Node<WorkflowCanvasNodeData, "workflowNode">;

const NODE_ICONS: Record<WorkflowNodeType, typeof Play> = {
  trigger: Play,
  http_request: Globe,
  webhook: Webhook,
  condition: GitBranch,
  transform_data: Sliders,
  ai_processing: Bot,
  send_email: Mail,
  approval: CheckSquare,
  delay: Clock,
  end: Flag,
};

/**
 * Nodo visual personalizado del Flow Builder con contratos de entrada y salida.
 */
export function WorkflowNodeCard({ data, selected }: NodeProps<WorkflowFlowNode>) {
  const Icon = NODE_ICONS[data.nodeType] ?? Play;
  const showTarget = data.nodeType !== "trigger";
  const showSource = data.nodeType !== "end";

  return (
    <div
      className={`min-w-[200px] rounded-xl border bg-slate-900 px-3.5 py-2.5 shadow-md transition ${
        selected
          ? "border-indigo-400 ring-2 ring-indigo-500/30"
          : "border-slate-700/80 hover:border-slate-600"
      }`}
    >
      {showTarget && (
        <Handle
          type="target"
          position={Position.Left}
          className="!h-3 !w-3 !border-2 !border-slate-900 !bg-indigo-400"
        />
      )}

      <div className="flex items-center gap-2.5">
        <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-indigo-500/15 text-indigo-300">
          <Icon className="h-4 w-4" aria-hidden="true" />
        </div>
        <div className="min-w-0">
          <p className="text-[10px] font-semibold tracking-wider text-indigo-300 uppercase">
            {data.category}
          </p>
          <p className="truncate text-sm font-medium text-white">{data.label}</p>
        </div>
      </div>

      {showSource && (
        <Handle
          type="source"
          position={Position.Right}
          className="!h-3 !w-3 !border-2 !border-slate-900 !bg-emerald-400"
        />
      )}
    </div>
  );
}
