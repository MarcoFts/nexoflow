import { expect, test, type Page } from "@playwright/test";

function readEnv(key: string, fallback: string): string {
  const proc = (globalThis as { process?: { env?: Record<string, string | undefined> } }).process;
  return proc?.env?.[key] || fallback;
}

const E2E_EMAIL = readEnv("E2E_EMAIL", "session.test@acme.local");
const E2E_PASSWORD = readEnv("E2E_PASSWORD", "NexoFlowDemo2026!");

interface RuntimeErrors {
  consoleErrors: string[];
  pageErrors: string[];
  serverErrors: string[];
}

function attachRuntimeMonitors(page: Page): RuntimeErrors {
  const state: RuntimeErrors = {
    consoleErrors: [],
    pageErrors: [],
    serverErrors: [],
  };

  page.on("console", (msg) => {
    if (msg.type() === "error") {
      state.consoleErrors.push(msg.text());
    }
  });
  page.on("pageerror", (err) => {
    state.pageErrors.push(err.message);
  });
  page.on("response", (res) => {
    if (res.status() >= 500) {
      state.serverErrors.push(`${res.status()} ${res.url()}`);
    }
  });

  return state;
}

function assertNoRuntimeErrors(state: RuntimeErrors): void {
  expect(state.consoleErrors, "No deben existir errores de consola").toEqual([]);
  expect(state.pageErrors, "No deben existir excepciones no capturadas").toEqual([]);
  expect(state.serverErrors, "No deben existir respuestas HTTP 5xx").toEqual([]);
}

async function loginToDashboard(page: Page): Promise<void> {
  await page.goto("/login");
  await page.getByLabel("Correo electrónico").fill(E2E_EMAIL);
  await page.getByLabel("Contraseña").fill(E2E_PASSWORD);
  await page.getByRole("button", { name: /Iniciar sesión/i }).click();
  await expect(page).not.toHaveURL(/\/login/, { timeout: 15_000 });
}

test.describe("NexoFlow v2.0.0 Enterprise E2E", () => {
  test("inicia sesión y mantiene la sesión tras recargar el navegador", async ({ page }) => {
    await loginToDashboard(page);
    const errors = attachRuntimeMonitors(page);

    await expect(page.getByText(/Resumen|Overview/i).first()).toBeVisible({ timeout: 10_000 });

    await page.reload({ waitUntil: "networkidle" });
    await expect(page).not.toHaveURL(/\/login/);
    await expect(page.getByText(/Resumen|Overview/i).first()).toBeVisible({ timeout: 10_000 });

    assertNoRuntimeErrors(errors);
  });

  test("genera un DAG validado con AI Flow Copilot, lo aplica al canvas y abre Tests", async ({
    page,
  }) => {
    await loginToDashboard(page);
    const errors = attachRuntimeMonitors(page);

    await page.goto("/workflows");
    const openFlowLink = page.locator('a[href^="/workflows/"]').first();
    await expect(openFlowLink).toBeVisible({ timeout: 10_000 });
    await openFlowLink.click();

    await expect(page).toHaveURL(/\/workflows\/[0-9a-f-]+/i);

    await page.getByRole("button", { name: /AI Copilot/i }).click();
    const promptInput = page.getByLabel("Describe el workflow que deseas construir");
    await promptInput.fill(
      "Recibe webhook de factura, extrae datos con IA, si monto > 5000 pide aprobación con quórum de 2 y envía correo",
    );
    await page.getByRole("button", { name: /Generar flujo con IA/i }).click();

    await expect(page.getByText(/Grafo DAG válido/i).first()).toBeVisible({ timeout: 15_000 });
    await page.getByRole("button", { name: /Aplicar al canvas/i }).click();
    await expect(page.getByText(/nodos ordenados/i)).toBeVisible();

    await page.getByRole("button", { name: /^Tests$/i }).click();
    await expect(page.getByText(/Sandbox|Casos de prueba/i).first()).toBeVisible();

    assertNoRuntimeErrors(errors);
  });

  test("navega por Execution Center, Security Hub y System Status v2.0.0", async ({ page }) => {
    await loginToDashboard(page);
    const errors = attachRuntimeMonitors(page);

    await page.goto("/executions");
    await expect(page.getByRole("tab", { name: /Ejecuciones/i })).toBeVisible();
    await expect(page.getByRole("tab", { name: /Programaciones \(Cron\)/i })).toBeVisible();
    await expect(page.getByRole("tab", { name: /Dead-Letter Queue/i })).toBeVisible();

    await page.goto("/settings");
    await expect(page.getByRole("tab", { name: /General & Sesiones/i })).toBeVisible();
    await expect(page.getByRole("tab", { name: /Seguridad & MFA/i })).toBeVisible();
    await expect(page.getByRole("tab", { name: /SSO OIDC/i })).toBeVisible();
    await expect(page.getByRole("tab", { name: /Cifrado & KMS/i })).toBeVisible();
    await expect(page.getByRole("tab", { name: /Auditoría & SIEM/i })).toBeVisible();
    await expect(page.getByRole("tab", { name: /Egress Firewall/i })).toBeVisible();

    await expect(page.getByText(/Observabilidad/i).first()).toBeVisible();
    await expect(page.getByText(/2\.0\.0/).first()).toBeVisible();

    assertNoRuntimeErrors(errors);
  });
});
