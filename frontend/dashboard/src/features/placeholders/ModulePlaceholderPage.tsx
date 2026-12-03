import { Layers } from "lucide-react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/Card";
import { EmptyState, PageHeader } from "@/components/FeedbackStates";

/**
 * Vista informativa para módulos planificados en las siguientes fases de NexoFlow.
 */
export function ModulePlaceholderPage({
  title,
  description,
  phaseLabel,
  capabilities,
}: {
  title: string;
  description: string;
  phaseLabel: string;
  capabilities: string[];
}) {
  return (
    <div className="space-y-6">
      <PageHeader title={title} description={description} />
      <Card>
        <CardHeader>
          <CardTitle>{phaseLabel}</CardTitle>
          <CardDescription>Módulo incluido en la hoja de ruta oficial de NexoFlow.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <EmptyState
            icon={<Layers className="h-5 w-5" />}
            title={`Módulo ${title} preparado en arquitectura`}
            description="Su navegación y aislamiento multi-tenant están listos para la implementación progresiva."
          />
          <ul className="grid gap-2 text-xs text-slate-300 sm:grid-cols-2">
            {capabilities.map((cap) => (
              <li
                key={cap}
                className="rounded-lg border border-slate-800 bg-slate-950/60 px-3 py-2"
              >
                {cap}
              </li>
            ))}
          </ul>
        </CardContent>
      </Card>
    </div>
  );
}
