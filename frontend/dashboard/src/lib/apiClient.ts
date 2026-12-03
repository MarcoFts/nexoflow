import { env } from "@/lib/env";

// Token de acceso mantenido exclusivamente en memoria (nunca en localStorage/sessionStorage)
let inMemoryAccessToken: string | null = null;
let accessTokenIssuedAt = 0;
let inMemoryCsrfToken: string | null = null;
let inFlightRefreshPromise: Promise<RefreshResult> | null = null;
let sessionExpiredHandler: (() => void) | null = null;

export interface RefreshResult {
  access_token: string;
  session_id: string;
}

const SKIP_BEARER_PATHS = new Set([
  "/auth/csrf/",
  "/auth/login/",
  "/auth/register/",
  "/auth/refresh/",
]);

const SKIP_REFRESH_PATHS = new Set([
  "/auth/csrf/",
  "/auth/login/",
  "/auth/register/",
  "/auth/refresh/",
  "/auth/logout/",
  "/auth/verify-email/",
  "/auth/password-reset/request/",
  "/auth/password-reset/confirm/",
]);

/**
 * Almacena o limpia el access_token JWT en memoria junto con su instante de emisión.
 */
export function setAccessToken(token: string | null): void {
  inMemoryAccessToken = token;
  accessTokenIssuedAt = token ? Date.now() : 0;
}

/**
 * Obtiene el access_token JWT actual desde memoria.
 */
export function getAccessToken(): string | null {
  return inMemoryAccessToken;
}

/**
 * Retorna la antigüedad en milisegundos del access_token en memoria.
 */
export function getAccessTokenAgeMs(): number {
  return accessTokenIssuedAt ? Date.now() - accessTokenIssuedAt : Number.POSITIVE_INFINITY;
}

/**
 * Guarda en memoria el token CSRF devuelto por el backend como respaldo.
 */
export function setCsrfToken(token: string | null): void {
  inMemoryCsrfToken = token;
}

/**
 * Registra el manejador a invocar cuando falla la renovación automática de sesión.
 */
export function setSessionExpiredHandler(handler: (() => void) | null): void {
  sessionExpiredHandler = handler;
}

/**
 * Reinicia el estado interno de autenticación en memoria (uso en pruebas unitarias).
 */
export function resetAuthClientState(): void {
  inMemoryAccessToken = null;
  accessTokenIssuedAt = 0;
  inMemoryCsrfToken = null;
  inFlightRefreshPromise = null;
  sessionExpiredHandler = null;
}

/**
 * Lee el valor de la cookie csrftoken emitida por Django o su respaldo en memoria.
 */
export function getCsrfCookie(): string | null {
  if (typeof document !== "undefined") {
    const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    if (match) {
      return decodeURIComponent(match[1]);
    }
  }
  return inMemoryCsrfToken;
}

/**
 * Error tipado para respuestas HTTP fallidas desde la API de NexoFlow.
 */
export class ApiError extends Error {
  readonly status: number;
  readonly payload?: unknown;

  constructor(message: string, status: number, payload?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.payload = payload;
  }
}

function extractErrorMessage(payload: unknown, status: number): string {
  if (payload && typeof payload === "object") {
    const record = payload as Record<string, unknown>;
    if (typeof record.detail === "string" && record.detail.trim()) {
      return record.detail;
    }
    const firstKey = Object.keys(record)[0];
    if (firstKey) {
      const value = record[firstKey];
      if (Array.isArray(value) && typeof value[0] === "string") {
        return value[0];
      }
      if (typeof value === "string") {
        return value;
      }
    }
  }
  return `Error HTTP ${status} en la solicitud.`;
}

const MUTATING_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);

async function rawApiRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const url = `${env.VITE_API_BASE_URL}${path}`;
  const method = (init?.method ?? "GET").toUpperCase();
  const headers = new Headers(init?.headers);

  if (!headers.has("Content-Type") && init?.body !== undefined) {
    headers.set("Content-Type", "application/json");
  }

  if (inMemoryAccessToken && !SKIP_BEARER_PATHS.has(path) && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${inMemoryAccessToken}`);
  }

  if (MUTATING_METHODS.has(method)) {
    const csrfToken = getCsrfCookie();
    if (csrfToken && !headers.has("X-CSRFToken")) {
      headers.set("X-CSRFToken", csrfToken);
    }
  }

  const response = await fetch(url, {
    credentials: "include",
    ...init,
    method,
    headers,
  });

  if (!response.ok) {
    let parsedBody: unknown = null;
    try {
      parsedBody = await response.json();
    } catch {
      // Cuerpo no JSON; se usará el mensaje HTTP por defecto
    }
    throw new ApiError(
      extractErrorMessage(parsedBody, response.status),
      response.status,
      parsedBody,
    );
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}

/**
 * Garantiza que exista un token CSRF disponible antes de ejecutar peticiones mutantes.
 */
export async function ensureCsrfToken(): Promise<string> {
  const existing = getCsrfCookie();
  if (existing) {
    return existing;
  }
  const data = await rawApiRequest<{ csrfToken: string }>("/auth/csrf/");
  setCsrfToken(data.csrfToken);
  return data.csrfToken;
}

/**
 * Renueva el access_token en vuelo único (single-flight) para evitar colisiones anti-replay.
 */
export function refreshSessionSingleFlight(): Promise<RefreshResult> {
  if (inFlightRefreshPromise) {
    return inFlightRefreshPromise;
  }

  inFlightRefreshPromise = (async () => {
    await ensureCsrfToken();
    const data = await rawApiRequest<RefreshResult>("/auth/refresh/", {
      method: "POST",
      body: JSON.stringify({}),
    });
    setAccessToken(data.access_token);
    return data;
  })().finally(() => {
    inFlightRefreshPromise = null;
  });

  return inFlightRefreshPromise;
}

/**
 * Cliente HTTP tipado con Bearer en memoria, cookies HttpOnly, CSRF y reintento ante 401.
 */
export async function apiRequest<T>(path: string, init?: RequestInit): Promise<T> {
  try {
    return await rawApiRequest<T>(path, init);
  } catch (err) {
    if (!(err instanceof ApiError) || err.status !== 401 || SKIP_REFRESH_PATHS.has(path)) {
      throw err;
    }

    try {
      await refreshSessionSingleFlight();
    } catch {
      setAccessToken(null);
      sessionExpiredHandler?.();
      throw err;
    }

    return rawApiRequest<T>(path, init);
  }
}
