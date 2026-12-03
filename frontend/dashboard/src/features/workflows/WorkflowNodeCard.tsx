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
import type { LiveNodeState } from "@/types/execution";
import type { WorkflowNodeType } from "@/types/workflow";

export interface WorkflowCanvasNodeData extends Record<string, unknown> {
  label: string;
  nodeType: WorkflowNodeType;
  category: string;
  config: Record<string, unknown>;
  liveState?: LiveNodeState;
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

function resolveLiveBorderClass(liveState?: LiveNodeState, selected?: boolean): string {
  if (liveState?.status === "running") {
    return "border-orange-400 ring-2 ring-orange-500/40 animate-pulse";
  }
  if (liveState?.status === "completed") {
    return "border-emerald-400/80 ring-1 ring-emerald-500/30";
  }
  if (liveState?.status === "waiting_approval") {
    return "border-amber-400 ring-2 ring-amber-500/35 animate-pulse";
  }
  if (liveState?.status === "failed") {
    return "border-rose-500 ring-2 ring-rose-500/40";
  }
  return selected
    ? "border-orange-400 ring-2 ring-orange-500/30"
    : "border-white/15/80 hover:border-slate-600";
}

/**
 * Nodo visual personalizado del Flow Builder con contratos de entrada, salida y estado SSE en vivo.
 */
export function WorkflowNodeCard({ data, selected }: NodeProps<WorkflowFlowNode>) {
  const Icon = NODE_ICONS[data.nodeType] ?? Play;
  const showTarget = data.nodeType !== "trigger";
  const showSource = data.nodeType !== "end";
  const live = data.liveState;

  return (
    <div
      className={`min-w-[200px] rounded-xl border bg-[#121215] px-3.5 py-2.5 shadow-md transition ${resolveLiveBorderClass(live, selected)}`}
    >
      {showTarget && (
        <Handle
          type="target"
          position={Position.Left}
          className="!h-3 !w-3 !border-2 !border-slate-900 !bg-orange-400"
        />
      )}

      <div className="flex items-center gap-2.5">
        <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-orange-500/15 text-orange-300">
          <Icon className="h-4 w-4" aria-hidden="true" />
        </div>
        <div className="min-w-0 flex-1">
          <p className="text-[10px] font-semibold tracking-wider text-orange-300 uppercase">
            {data.category}
          </p>
          <p className="truncate text-sm font-medium text-white">{data.label}</p>
        </div>
      </div>

      {live && (
        <div
          data-testid={`live-node-badge-${live.node_id}`}
          className="mt-2 flex items-center justify-between border-t border-white/[0.06] pt-1.5 text-[10px]"
        >
          <span className="font-medium text-zinc-300 uppercase">{live.status}</span>
          {typeof live.duration_ms === "number" && (
            <span className="font-mono text-zinc-400">{live.duration_ms} ms</span>
          )}
        </div>
      )}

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
