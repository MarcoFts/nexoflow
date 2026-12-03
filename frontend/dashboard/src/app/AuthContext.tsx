import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import {
  getAccessToken,
  getAccessTokenAgeMs,
  setAccessToken,
  setSessionExpiredHandler,
} from "@/lib/apiClient";
import * as authService from "@/services/authService";
import type { UserOrganizationSummary, UserProfile } from "@/types/auth";

export type AuthStatus = "loading" | "authenticated" | "unauthenticated";

const PROACTIVE_REFRESH_INTERVAL_MS = 12 * 60 * 1000;
const TOKEN_STALE_THRESHOLD_MS = 11 * 60 * 1000;

interface AuthContextValue {
  status: AuthStatus;
  user: UserProfile | null;
  organizations: UserOrganizationSummary[];
  activeOrgId: string | null;
  activeOrganization: UserOrganizationSummary | null;
  setActiveOrgId: (orgId: string) => void;
  login: (
    email: string,
    password: string,
  ) => Promise<{ mfaRequired: boolean; challengeToken?: string; methods?: string[] }>;
  completeMfaLogin?: (challengeToken: string, code: string, useRecovery?: boolean) => Promise<void>;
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

  const clearSessionState = useCallback(() => {
    setAccessToken(null);
    setUser(null);
    setOrganizations([]);
    setActiveOrgIdState(null);
    setStatus("unauthenticated");
  }, []);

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
    setSessionExpiredHandler(clearSessionState);
    return () => {
      setSessionExpiredHandler(null);
    };
  }, [clearSessionState]);

  useEffect(() => {
    let active = true;

    async function bootstrapSession() {
      try {
        if (!getAccessToken()) {
          await authService.refreshAccessToken();
        }
        if (!active) return;
        await syncProfile();
      } catch {
        if (!active) return;
        clearSessionState();
      }
    }

    void bootstrapSession();
    return () => {
      active = false;
    };
  }, [clearSessionState, syncProfile]);

  useEffect(() => {
    if (status !== "authenticated") {
      return;
    }

    const intervalId = window.setInterval(() => {
      authService.refreshAccessToken().catch(() => {
        // Si la sesión fue revocada en el servidor, el siguiente intento 401 limpiará el estado
      });
    }, PROACTIVE_REFRESH_INTERVAL_MS);

    const handleVisibilityChange = () => {
      if (
        document.visibilityState === "visible" &&
        getAccessTokenAgeMs() >= TOKEN_STALE_THRESHOLD_MS
      ) {
        authService.refreshAccessToken().catch(() => {});
      }
    };

    document.addEventListener("visibilitychange", handleVisibilityChange);
    return () => {
      window.clearInterval(intervalId);
      document.removeEventListener("visibilitychange", handleVisibilityChange);
    };
  }, [status]);

  const login = useCallback(
    async (email: string, password: string) => {
      const result = await authService.login({ email, password });
      if (result.mfa_required && result.mfa_challenge_token) {
        return {
          mfaRequired: true,
          challengeToken: result.mfa_challenge_token,
          methods: result.methods ?? ["totp"],
        };
      }
      await syncProfile();
      return { mfaRequired: false };
    },
    [syncProfile],
  );

  const completeMfaLogin = useCallback(
    async (challengeToken: string, code: string, useRecovery = false) => {
      await authService.verifyMfaLogin({
        mfa_challenge_token: challengeToken,
        ...(useRecovery ? { recovery_code: code } : { code }),
      });
      await syncProfile();
    },
    [syncProfile],
  );

  const logout = useCallback(async () => {
    await authService.logout();
    clearSessionState();
  }, [clearSessionState]);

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
        completeMfaLogin,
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
