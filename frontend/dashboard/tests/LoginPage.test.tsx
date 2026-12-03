import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import * as AuthContextModule from "@/app/AuthContext";
import { LoginPage } from "@/features/auth/LoginPage";
import { ApiError } from "@/lib/apiClient";

describe("LoginPage", () => {
  it("valida campos y ejecuta login exitoso", async () => {
    const loginMock = vi.fn().mockResolvedValue(undefined);
    vi.spyOn(AuthContextModule, "useAuth").mockReturnValue({
      status: "unauthenticated",
      user: null,
      organizations: [],
      activeOrgId: null,
      activeOrganization: null,
      setActiveOrgId: vi.fn(),
      login: loginMock,
      logout: vi.fn(),
      refreshProfile: vi.fn(),
    });

    render(
      <MemoryRouter>
        <LoginPage />
      </MemoryRouter>,
    );

    fireEvent.click(screen.getByRole("button", { name: /Iniciar sesión/i }));
    expect(await screen.findByText(/Ingresa un correo electrónico válido/i)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/Correo electrónico/i), {
      target: { value: "marco@nexoflow.dev" },
    });
    fireEvent.change(screen.getByLabelText(/Contraseña/i), {
      target: { value: "NexoFlow#Secure2026!" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Iniciar sesión/i }));

    await waitFor(() => {
      expect(loginMock).toHaveBeenCalledWith("marco@nexoflow.dev", "NexoFlow#Secure2026!");
    });
  });

  it("muestra alerta cuando el backend rechaza las credenciales", async () => {
    const loginMock = vi.fn().mockRejectedValue(new ApiError("Credenciales inválidas.", 401));
    vi.spyOn(AuthContextModule, "useAuth").mockReturnValue({
      status: "unauthenticated",
      user: null,
      organizations: [],
      activeOrgId: null,
      activeOrganization: null,
      setActiveOrgId: vi.fn(),
      login: loginMock,
      logout: vi.fn(),
      refreshProfile: vi.fn(),
    });

    render(
      <MemoryRouter>
        <LoginPage />
      </MemoryRouter>,
    );

    fireEvent.change(screen.getByLabelText(/Correo electrónico/i), {
      target: { value: "marco@nexoflow.dev" },
    });
    fireEvent.change(screen.getByLabelText(/Contraseña/i), {
      target: { value: "wrong-pass" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Iniciar sesión/i }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent("Credenciales inválidas.");
    });
  });
});
