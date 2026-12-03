import { StrictMode } from "react";
import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider, useAuth } from "@/app/AuthContext";
import {
  apiRequest,
  getAccessToken,
  refreshSessionSingleFlight,
  resetAuthClientState,
  setAccessToken,
  setSessionExpiredHandler,
} from "@/lib/apiClient";

function AuthProbe() {
  const { status, user } = useAuth();
  return <div data-testid="auth-probe">{`${status}:${user?.email ?? "none"}`}</div>;
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("SessionRefresh", () => {
  beforeEach(() => {
    resetAuthClientState();
  });

  afterEach(() => {
    resetAuthClientState();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("deduplica refresh concurrentes en StrictMode para evitar falsos positivos anti-replay", async () => {
    let refreshCount = 0;

    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/auth/csrf/")) {
        return jsonResponse({ csrfToken: "csrf-test-token" });
      }
      if (url.endsWith("/auth/refresh/")) {
        refreshCount += 1;
        await new Promise((resolve) => setTimeout(resolve, 15));
        return jsonResponse({ access_token: "fresh-jwt-token", session_id: "sess-1" });
      }
      if (url.endsWith("/auth/me/")) {
        return jsonResponse({
          user: {
            id: "user-1",
            email: "marco@nexoflow.dev",
            full_name: "Marco Fuentes",
            is_email_verified: true,
            is_platform_admin: false,
            created_at: "2026-01-01T00:00:00Z",
          },
          organizations: [],
        });
      }
      return jsonResponse({ detail: "Not found" }, 404);
    });
    vi.stubGlobal("fetch", fetchMock);

    const [r1, r2] = await Promise.all([
      refreshSessionSingleFlight(),
      refreshSessionSingleFlight(),
    ]);
    expect(r1.access_token).toBe("fresh-jwt-token");
    expect(r2.access_token).toBe("fresh-jwt-token");
    expect(refreshCount).toBe(1);

    resetAuthClientState();
    refreshCount = 0;

    render(
      <StrictMode>
        <AuthProvider>
          <AuthProbe />
        </AuthProvider>
      </StrictMode>,
    );

    await waitFor(() => {
      expect(screen.getByTestId("auth-probe")).toHaveTextContent(
        "authenticated:marco@nexoflow.dev",
      );
    });
    expect(refreshCount).toBe(1);
  });

  it("reintenta peticiones 401 concurrentes con una única renovación single-flight", async () => {
    setAccessToken("expired-jwt");
    let refreshCount = 0;
    const authHeadersSeen: string[] = [];

    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/auth/csrf/")) {
        return jsonResponse({ csrfToken: "csrf-test-token" });
      }
      if (url.endsWith("/auth/refresh/")) {
        refreshCount += 1;
        await new Promise((resolve) => setTimeout(resolve, 10));
        return jsonResponse({ access_token: "renewed-jwt", session_id: "sess-1" });
      }
      if (url.endsWith("/organizations/")) {
        const auth = new Headers(init?.headers).get("Authorization") ?? "";
        authHeadersSeen.push(auth);
        if (auth === "Bearer expired-jwt") {
          return jsonResponse({ detail: "Token expirado." }, 401);
        }
        if (auth === "Bearer renewed-jwt") {
          return jsonResponse({ organizations: [] }, 200);
        }
      }
      return jsonResponse({ detail: "Unauthorized" }, 401);
    });
    vi.stubGlobal("fetch", fetchMock);

    const [res1, res2] = await Promise.all([
      apiRequest<{ organizations: unknown[] }>("/organizations/"),
      apiRequest<{ organizations: unknown[] }>("/organizations/"),
    ]);

    expect(res1.organizations).toEqual([]);
    expect(res2.organizations).toEqual([]);
    expect(refreshCount).toBe(1);
    expect(authHeadersSeen).toEqual([
      "Bearer expired-jwt",
      "Bearer expired-jwt",
      "Bearer renewed-jwt",
      "Bearer renewed-jwt",
    ]);
  });

  it("limpia el token en memoria y notifica expiración cuando el refresh falla", async () => {
    setAccessToken("expired-jwt");
    const onExpired = vi.fn();
    setSessionExpiredHandler(onExpired);

    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/auth/csrf/")) {
        return jsonResponse({ csrfToken: "csrf-test-token" });
      }
      if (url.endsWith("/auth/refresh/")) {
        return jsonResponse({ detail: "Sesión revocada." }, 401);
      }
      return jsonResponse({ detail: "Token expirado." }, 401);
    });
    vi.stubGlobal("fetch", fetchMock);

    await expect(apiRequest("/organizations/")).rejects.toThrow("Token expirado.");
    expect(getAccessToken()).toBeNull();
    expect(onExpired).toHaveBeenCalledTimes(1);
  });
});
