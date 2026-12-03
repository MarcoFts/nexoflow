import type { ReactNode } from "react";
import { ArrowRight, CheckCircle2, Lock, ShieldCheck, Sparkles, Webhook } from "lucide-react";
import { BrandMark } from "@/components/BrandMark";

const ARCHITECTURE_PILLARS = [
  { label: "PostgreSQL RLS", detail: "17 tablas aisladas por tenant" },
  { label: "AES-256-GCM", detail: "Cifrado con AAD + rotación" },
  { label: "Anti-SSRF + HMAC", detail: "Pinning TLS y anti-replay" },
  { label: "AI Guardrails", detail: "Pydantic + anti-injection" },
];

/**
 * Layout asimétrico 60/40 para pantallas de autenticación con arquitectura real de NexoFlow.
 */
export function AuthSplitLayout({ children }: { children: ReactNode }) {
  return (
    <div className="grid min-h-screen bg-[#0B0B0D] text-zinc-100 lg:grid-cols-12">
      {/* Panel izquierdo técnico-editorial */}
      <aside className="nf-dot-grid hidden flex-col justify-between border-r border-white/[0.07] p-10 lg:col-span-7 lg:flex xl:p-14">
        <div className="flex items-center gap-3">
          <BrandMark className="h-9 w-9" />
          <div>
            <p className="font-display text-base font-semibold tracking-tight text-white">
              NexoFlow
            </p>
            <p className="font-mono text-[11px] text-zinc-500">Connect. Automate. Evolve.</p>
          </div>
        </div>

        <div className="max-w-xl space-y-8">
          <div className="space-y-3">
            <p className="font-mono text-xs uppercase tracking-[0.14em] text-orange-400">
              Orquestación determinista multi-tenant
            </p>
            <h2 className="font-display text-4xl font-bold leading-[1.1] tracking-[-0.03em] text-white">
              Automatización empresarial con seguridad verificable en cada nodo.
            </h2>
            <p className="text-sm leading-relaxed text-zinc-400">
              Diseña grafos DAG versionados, ejecuta conectores protegidos contra SSRF, valida
              salidas de IA con Pydantic y pausa flujos críticos para aprobación humana.
            </p>
          </div>

          {/* Vista previa técnica de un flujo real */}
          <div className="rounded-lg border border-white/10 bg-[#121215]/95 p-4">
            <div className="mb-3 flex items-center justify-between border-b border-white/[0.06] pb-2.5">
              <span className="font-mono text-[11px] text-zinc-400">dag://enterprise-order-v4</span>
              <span className="inline-flex items-center gap-1.5 font-mono text-[11px] text-emerald-400">
                <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
                idempotency: active
              </span>
            </div>
            <div className="flex flex-wrap items-center gap-2 font-mono text-[11px]">
              <span className="inline-flex items-center gap-1.5 rounded border border-white/10 bg-[#18181C] px-2.5 py-1.5 text-zinc-200">
                <Webhook className="h-3.5 w-3.5 text-orange-400" aria-hidden="true" />
                Webhook HMAC
              </span>
              <ArrowRight className="h-3.5 w-3.5 text-zinc-600" aria-hidden="true" />
              <span className="inline-flex items-center gap-1.5 rounded border border-white/10 bg-[#18181C] px-2.5 py-1.5 text-zinc-200">
                <Lock className="h-3.5 w-3.5 text-zinc-400" aria-hidden="true" />
                Data PII Mask
              </span>
              <ArrowRight className="h-3.5 w-3.5 text-zinc-600" aria-hidden="true" />
              <span className="inline-flex items-center gap-1.5 rounded border border-white/10 bg-[#18181C] px-2.5 py-1.5 text-zinc-200">
                <Sparkles className="h-3.5 w-3.5 text-orange-400" aria-hidden="true" />
                AI Pydantic
              </span>
              <ArrowRight className="h-3.5 w-3.5 text-zinc-600" aria-hidden="true" />
              <span className="inline-flex items-center gap-1.5 rounded border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-1.5 text-emerald-300">
                <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                Approval Gate
              </span>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            {ARCHITECTURE_PILLARS.map((item) => (
              <div
                key={item.label}
                className="rounded-md border border-white/[0.07] bg-[#121215]/70 px-3.5 py-2.5"
              >
                <p className="flex items-center gap-1.5 font-mono text-xs font-medium text-zinc-200">
                  <ShieldCheck className="h-3.5 w-3.5 text-orange-400" aria-hidden="true" />
                  {item.label}
                </p>
                <p className="mt-0.5 text-[11px] text-zinc-500">{item.detail}</p>
              </div>
            ))}
          </div>
        </div>

        <p className="font-mono text-[11px] text-zinc-600">
          NexoFlow Platform v1.0.0 · Monolito Modular Django + React
        </p>
      </aside>

      {/* Panel derecho de acceso */}
      <main className="flex items-center justify-center px-6 py-12 lg:col-span-5">
        <div className="w-full max-w-sm space-y-6">
          <div className="flex items-center gap-2.5 lg:hidden">
            <BrandMark className="h-8 w-8" />
            <span className="font-display text-sm font-semibold text-white">NexoFlow</span>
          </div>
          {children}
        </div>
      </main>
    </div>
  );
}
