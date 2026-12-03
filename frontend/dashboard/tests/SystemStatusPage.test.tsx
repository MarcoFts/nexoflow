import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { SystemStatusPage } from "@/features/system/SystemStatusPage";
import * as healthService from "@/services/healthService";

function renderWithQuery(ui: React.ReactNode) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, retryDelay: 0 } },
  });
  return render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
}

describe("SystemStatusPage", () => {
  it("muestra estado de carga y luego los servicios operativos", async () => {
    vi.spyOn(healthService, "fetchSystemHealth").mockResolvedValue({
      status: "ok",
      version: "0.1.0-phase1",
      checks: { database: "ok", redis: "ok" },
    });

    renderWithQuery(<SystemStatusPage />);

    expect(
      screen.getByText(/Verificando conectividad con la API de NexoFlow/i),
    ).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText("Backend API")).toBeInTheDocument();
      expect(screen.getByText("PostgreSQL 16")).toBeInTheDocument();
      expect(screen.getByText("Redis 7")).toBeInTheDocument();
    });
  });

  it("muestra alerta clara cuando falla la conexión con el backend", async () => {
    vi.spyOn(healthService, "fetchSystemHealth").mockRejectedValue(new Error("Network error"));

    renderWithQuery(<SystemStatusPage />);

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(
        /No fue posible conectar con el backend/i,
      );
    });
  });
});
