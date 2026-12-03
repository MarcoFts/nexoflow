import { useState, type FormEvent } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { CheckCircle2, ShieldCheck, XCircle } from "lucide-react";
import { Link, useSearchParams } from "react-router";
import { Button } from "@/components/Button";
import { Card, CardContent } from "@/components/Card";
import { ErrorAlert, LoadingSkeleton } from "@/components/FeedbackStates";
import { Input } from "@/components/Input";
import { AuthSplitLayout } from "@/layouts/AuthSplitLayout";
import { ApiError } from "@/lib/apiClient";
import {
  inspectSignedApprovalLink,
  submitSignedApprovalDecision,
} from "@/services/dataEngineService";

/**
 * Pantalla pública minimalista para confirmar aprobaciones mediante enlace firmado HMAC.
 */
export function SignedApprovalConfirmPage() {
  const [searchParams] = useSearchParams();
  const orgId = searchParams.get("org") ?? "";
  const token = searchParams.get("token") ?? "";

  const [comment, setComment] = useState("");
  const [decisionResult, setDecisionResult] = useState<string | null>(null);
  const [submitError, setSubmitError] = useState<string | null>(null);

  const inspectQuery = useQuery({
    queryKey: ["signed-approval", orgId, token],
    queryFn: () => inspectSignedApprovalLink(orgId, token),
    enabled: Boolean(orgId && token),
    retry: false,
  });

  const decideMutation = useMutation({
    mutationFn: (decision: "approved" | "rejected") =>
      submitSignedApprovalDecision(orgId, { token, decision, comment }),
    onSuccess: (res) => {
      setSubmitError(null);
      setDecisionResult(
        `Decisión registrada (${res.approval.status}) para ${res.approval.workflow_name}.`,
      );
    },
    onError: (err) => {
      setSubmitError(err instanceof ApiError ? err.message : "No se pudo procesar la decisión.");
    },
  });

  const handleConfirm = (e: FormEvent, decision: "approved" | "rejected") => {
    e.preventDefault();
    decideMutation.mutate(decision);
  };

  return (
    <AuthSplitLayout>
      <div className="space-y-1.5">
        <div className="inline-flex items-center gap-1.5 rounded-full border border-orange-500/30 bg-orange-500/10 px-2.5 py-0.5 text-[11px] font-medium text-orange-300">
          <ShieldCheck className="h-3.5 w-3.5" />
          Aprobación firmada de un solo uso
        </div>
        <h1 className="font-display text-2xl font-semibold tracking-[-0.025em] text-white">
          Confirmar decisión operativa
        </h1>
      </div>

      <Card>
        <CardContent>
          {!orgId || !token ? (
            <ErrorAlert
              title="Enlace incompleto"
              message="Faltan parámetros de organización o token en la URL."
            />
          ) : decisionResult ? (
            <div className="space-y-4 text-center">
              <CheckCircle2 className="mx-auto h-10 w-10 text-emerald-400" />
              <p className="text-sm text-zinc-200">{decisionResult}</p>
              <Link
                to="/login"
                className="inline-flex w-full items-center justify-center rounded-md bg-[#FAFAFA] px-4 py-2 text-sm font-semibold text-[#0B0B0D] hover:bg-zinc-200"
              >
                Ir a NexoFlow
              </Link>
            </div>
          ) : inspectQuery.isLoading ? (
            <LoadingSkeleton label="Validando enlace firmado..." />
          ) : inspectQuery.isError ? (
            <ErrorAlert
              title="Enlace inválido o expirado"
              message={
                inspectQuery.error instanceof ApiError
                  ? inspectQuery.error.message
                  : "No fue posible validar el enlace de aprobación."
              }
            />
          ) : inspectQuery.data ? (
            <form className="space-y-4" onSubmit={(e) => handleConfirm(e, "approved")}>
              {submitError && <ErrorAlert title="Error al decidir" message={submitError} />}
              <div className="space-y-1 rounded-lg border border-white/[0.08] bg-[#0B0B0D]/70 p-3 text-xs">
                <p className="font-semibold text-white">
                  {inspectQuery.data.approval.workflow_name} · {inspectQuery.data.approval.node_id}
                </p>
                <p className="text-zinc-300">
                  {inspectQuery.data.approval.instructions || "Revisar y autorizar continuidad."}
                </p>
                <p className="text-zinc-400">
                  Aprobador asignado: <strong>{inspectQuery.data.intended_user_email}</strong>
                </p>
              </div>

              <Input
                label="Comentario (opcional)"
                placeholder="Autorizado tras verificación"
                value={comment}
                onChange={(e) => setComment(e.target.value)}
              />

              <div className="flex gap-2">
                <Button type="submit" loading={decideMutation.isPending}>
                  <CheckCircle2 className="h-4 w-4" />
                  Confirmar aprobación
                </Button>
                <Button
                  type="button"
                  variant="danger"
                  loading={decideMutation.isPending}
                  onClick={(e) => handleConfirm(e, "rejected")}
                >
                  <XCircle className="h-4 w-4" />
                  Rechazar
                </Button>
              </div>
            </form>
          ) : null}
        </CardContent>
      </Card>
    </AuthSplitLayout>
  );
}
