import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { setAccessToken } from "@/lib/apiClient";
import * as authService from "@/services/authService";
import type { UserOrganizationSummary, UserProfile } from "@/types/auth";

export type AuthStatus = "loading" | "authenticated" | "unauthenticated";

interface AuthContextValue {
  status: AuthStatus;
  user: UserProfile | null;
  organizations: UserOrganizationSummary[];
  activeOrgId: string | null;
  activeOrganization: UserOrganizationSummary | null;
  setActiveOrgId: (orgId: string) => void;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  refreshProfile: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

/**
 * Proveedor de autenticación en memoria y contexto de organización activa.
 */
export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthStatus>("loading");
  const [user, setUser] = useState<UserProfile | null>(null);
  const [organizations, setOrganizations] = useState<UserOrganizationSummary[]>([]);
  const [activeOrgId, setActiveOrgIdState] = useState<string | null>(null);

  const syncProfile = useCallback(async () => {
    const me = await authService.fetchMe();
    setUser(me.user);
    setOrganizations(me.organizations);
    setActiveOrgIdState((current) => {
      if (current && me.organizations.some((org) => org.organization_id === current)) {
        return current;
      }
      return me.organizations[0]?.organization_id ?? null;
    });
    setStatus("authenticated");
  }, []);

  useEffect(() => {
    let active = true;

    async function bootstrapSession() {
      try {
        await authService.initCsrf();
        await authService.refreshAccessToken();
        if (!active) return;
        await syncProfile();
      } catch {
        if (!active) return;
        setAccessToken(null);
        setUser(null);
        setOrganizations([]);
        setActiveOrgIdState(null);
        setStatus("unauthenticated");
      }
    }

    void bootstrapSession();
    return () => {
      active = false;
    };
  }, [syncProfile]);

  const login = useCallback(
    async (email: string, password: string) => {
      await authService.login({ email, password });
      await syncProfile();
    },
    [syncProfile],
  );

  const logout = useCallback(async () => {
    await authService.logout();
    setUser(null);
    setOrganizations([]);
    setActiveOrgIdState(null);
    setStatus("unauthenticated");
  }, []);

  const setActiveOrgId = useCallback((orgId: string) => {
    setActiveOrgIdState(orgId);
  }, []);

  const activeOrganization =
    organizations.find((org) => org.organization_id === activeOrgId) ?? null;

  return (
    <AuthContext.Provider
      value={{
        status,
        user,
        organizations,
        activeOrgId,
        activeOrganization,
        setActiveOrgId,
        login,
        logout,
        refreshProfile: syncProfile,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

/**
 * Hook para acceder al estado de autenticación y organización activa.
 */
export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth debe utilizarse dentro de un AuthProvider.");
  }
  return ctx;
}
