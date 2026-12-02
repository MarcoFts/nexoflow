import { env } from "@/lib/env";

/**
 * Error tipado para respuestas HTTP fallidas desde la API de NexoFlow.
 */
export class ApiError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

/**
 * Cliente HTTP base con soporte de cookies de sesión (credentials: "include")
 * y manejo seguro de errores sin exponer detalles internos.
 */
export async function apiRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const url = `${env.VITE_API_BASE_URL}${path}`;
  const response = await fetch(url, {
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      ...init?.headers,
    },
    ...init,
  });

  if (!response.ok) {
    throw new ApiError(`Error HTTP ${response.status} al consultar ${path}`, response.status);
  }

  return (await response.json()) as T;
}
