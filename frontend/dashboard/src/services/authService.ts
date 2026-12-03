import {
  apiRequest,
  ensureCsrfToken,
  refreshSessionSingleFlight,
  setAccessToken,
  setCsrfToken,
  type RefreshResult,
} from "@/lib/apiClient";
import type { LoginResponse, MeResponse, UserProfile, UserSession } from "@/types/auth";

/**
 * Inicializa la cookie CSRF para peticiones mutantes basadas en cookie.
 */
export async function initCsrf(): Promise<{ csrfToken: string }> {
  const data = await apiRequest<{ csrfToken: string }>("/auth/csrf/");
  setCsrfToken(data.csrfToken);
  return data;
}

/**
 * Inicia sesión y guarda el access_token JWT únicamente en memoria.
 */
export async function login(payload: { email: string; password: string }): Promise<LoginResponse> {
  const data = await apiRequest<LoginResponse>("/auth/login/", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  setAccessToken(data.access_token);
  return data;
}

/**
 * Registra una cuenta nueva en la plataforma.
 */
export function register(payload: {
  email: string;
  full_name: string;
  password: string;
}): Promise<{ user: UserProfile; detail: string }> {
  return apiRequest<{ user: UserProfile; detail: string }>("/auth/register/", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

/**
 * Renueva el access_token utilizando la cookie HttpOnly y CSRF en vuelo único.
 */
export function refreshAccessToken(): Promise<RefreshResult> {
  return refreshSessionSingleFlight();
}

/**
 * Cierra la sesión actual y limpia el access_token en memoria.
 */
export async function logout(): Promise<void> {
  try {
    await ensureCsrfToken();
    await apiRequest<{ detail: string }>("/auth/logout/", {
      method: "POST",
      body: JSON.stringify({}),
    });
  } finally {
    setAccessToken(null);
  }
}

/**
 * Revoca todas las sesiones activas del usuario autenticado.
 */
export async function logoutAll(): Promise<{ revoked_sessions: number }> {
  await ensureCsrfToken();
  const data = await apiRequest<{ revoked_sessions: number }>("/auth/logout-all/", {
    method: "POST",
    body: JSON.stringify({}),
  });
  setAccessToken(null);
  return data;
}

/**
 * Obtiene el perfil del usuario autenticado y sus organizaciones activas.
 */
export function fetchMe(): Promise<MeResponse> {
  return apiRequest<MeResponse>("/auth/me/");
}

/**
 * Lista las sesiones activas y recientes del usuario.
 */
export function fetchSessions(): Promise<{ sessions: UserSession[] }> {
  return apiRequest<{ sessions: UserSession[] }>("/auth/sessions/");
}

/**
 * Revoca una sesión específica por identificador.
 */
export function revokeSession(sessionId: string): Promise<void> {
  return apiRequest<void>(`/auth/sessions/${sessionId}/`, {
    method: "DELETE",
  });
}

/**
 * Solicita instrucciones de recuperación de contraseña.
 */
export function requestPasswordReset(email: string): Promise<{ detail: string }> {
  return apiRequest<{ detail: string }>("/auth/password-reset/request/", {
    method: "POST",
    body: JSON.stringify({ email }),
  });
}
