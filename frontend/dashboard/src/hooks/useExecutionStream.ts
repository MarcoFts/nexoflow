import { useEffect, useState } from "react";
import { subscribeExecutionStream } from "@/services/executionService";
import type {
  ExecutionStatus,
  ExecutionStreamEvent,
  LiveNodeState,
  NodeExecutionRecord,
} from "@/types/execution";

interface StreamState {
  executionId: string | null;
  nodeStates: Record<string, LiveNodeState>;
  executionStatus: ExecutionStatus | null;
  done: boolean;
}

/**
 * Hook que consume eventos SSE en tiempo real para iluminar nodos en el Flow Builder.
 */
export function useExecutionStream(orgId: string | null, executionId: string | null) {
  const [state, setState] = useState<StreamState>({
    executionId: null,
    nodeStates: {},
    executionStatus: null,
    done: false,
  });

  useEffect(() => {
    if (!orgId || !executionId) {
      return;
    }

    const controller = new AbortController();

    const handleEvent = (ev: ExecutionStreamEvent) => {
      if (ev.event === "snapshot") {
        const snapStatus = (ev.data.status as ExecutionStatus | undefined) ?? "running";
        const nodes = (ev.data.node_executions as NodeExecutionRecord[] | undefined) ?? [];
        const nextMap: Record<string, LiveNodeState> = {};
        for (const item of nodes) {
          nextMap[item.node_id] = {
            node_id: item.node_id,
            status: item.status,
            duration_ms: item.duration_ms,
            error: item.error_message || undefined,
          };
        }
        setState({
          executionId,
          nodeStates: nextMap,
          executionStatus: snapStatus,
          done: false,
        });
      } else if (ev.event === "execution.started") {
        setState((prev) => ({
          executionId,
          nodeStates: prev.executionId === executionId ? prev.nodeStates : {},
          executionStatus: "running",
          done: false,
        }));
      } else if (
        ev.event === "node.started" ||
        ev.event === "node.completed" ||
        ev.event === "node.waiting_approval" ||
        ev.event === "node.failed"
      ) {
        const nodeId = String(ev.data.node_id ?? "");
        const status = (ev.data.status as ExecutionStatus | undefined) ?? "running";
        if (nodeId) {
          setState((prev) => ({
            executionId,
            nodeStates: {
              ...(prev.executionId === executionId ? prev.nodeStates : {}),
              [nodeId]: {
                node_id: nodeId,
                status,
                duration_ms:
                  typeof ev.data.duration_ms === "number" ? ev.data.duration_ms : undefined,
                error: typeof ev.data.error === "string" ? ev.data.error : undefined,
              },
            },
            executionStatus: prev.executionId === executionId ? prev.executionStatus : "running",
            done: false,
          }));
        }
      } else if (ev.event === "execution.finished") {
        const finalStatus = (ev.data.status as ExecutionStatus | undefined) ?? "completed";
        setState((prev) => ({
          executionId,
          nodeStates: prev.executionId === executionId ? prev.nodeStates : {},
          executionStatus: finalStatus,
          done: true,
        }));
      }
    };

    void subscribeExecutionStream(orgId, executionId, {
      signal: controller.signal,
      onEvent: handleEvent,
      onError: () =>
        setState((prev) => ({
          executionId,
          nodeStates: prev.executionId === executionId ? prev.nodeStates : {},
          executionStatus: prev.executionId === executionId ? prev.executionStatus : null,
          done: true,
        })),
    }).finally(() => {
      if (!controller.signal.aborted) {
        setState((prev) => ({
          executionId,
          nodeStates: prev.executionId === executionId ? prev.nodeStates : {},
          executionStatus: prev.executionId === executionId ? prev.executionStatus : null,
          done: true,
        }));
      }
    });

    return () => {
      controller.abort();
    };
  }, [orgId, executionId]);

  const isCurrent = Boolean(executionId) && state.executionId === executionId;
  const nodeStates = isCurrent ? state.nodeStates : {};
  const executionStatus = isCurrent ? state.executionStatus : executionId ? "pending" : null;
  const isStreaming = Boolean(orgId && executionId) && (!isCurrent || !state.done);

  return { nodeStates, executionStatus, isStreaming };
}
