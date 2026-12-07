"use client";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { usePathname, useRouter } from "next/navigation";
import { ApiError, createClient, type ApiClient, type Me, type Role } from "@tradeeagle/api-client";
import { API_URL } from "./config";
import { getAccessToken, loginWithDevToken, logout as clearSession } from "./auth";

type AuthStatus = "loading" | "authenticated" | "anonymous" | "error";

interface AuthContextValue {
  api: ApiClient;
  status: AuthStatus;
  me: Me | null;
  error: unknown;
  login: (email: string, roles: Role[], tenantSlug?: string) => Promise<void>;
  logout: () => void;
  refreshMe: () => Promise<void>;
  hasRole: (...roles: Role[]) => boolean;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [status, setStatus] = useState<AuthStatus>("loading");
  const [me, setMe] = useState<Me | null>(null);
  const [error, setError] = useState<unknown>(null);

  const navRef = useRef({ router, pathname });
  navRef.current = { router, pathname };

  const handleUnauthorized = useCallback(() => {
    clearSession();
    setMe(null);
    setStatus("anonymous");
    const { router: r, pathname: p } = navRef.current;
    if (!p?.startsWith("/login")) r.replace(`/login?next=${encodeURIComponent(p || "/")}`);
  }, []);

  const api = useMemo(
    () => createClient({ baseUrl: API_URL, getToken: getAccessToken, onUnauthorized: handleUnauthorized }),
    [handleUnauthorized],
  );

  const refreshMe = useCallback(async () => {
    if (!getAccessToken()) {
      setMe(null);
      setStatus("anonymous");
      return;
    }
    try {
      const m = await api.me();
      setMe(m);
      setError(null);
      setStatus("authenticated");
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) return; // handled by onUnauthorized
      setError(e);
      setStatus("error");
    }
  }, [api]);

  useEffect(() => {
    void refreshMe();
  }, [refreshMe]);

  const login = useCallback(
    async (email: string, roles: Role[], tenantSlug?: string) => {
      await loginWithDevToken(api, { email, roles, tenant_slug: tenantSlug || undefined });
      const m = await api.me();
      setMe(m);
      setError(null);
      setStatus("authenticated");
    },
    [api],
  );

  const logout = useCallback(() => {
    clearSession();
    setMe(null);
    setStatus("anonymous");
    router.replace("/login");
  }, [router]);

  const hasRole = useCallback((...roles: Role[]) => !!me && roles.some((r) => me.roles.includes(r)), [me]);

  const value = useMemo<AuthContextValue>(
    () => ({ api, status, me, error, login, logout, refreshMe, hasRole }),
    [api, status, me, error, login, logout, refreshMe, hasRole],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
}

/** Shorthand for the authenticated API client. */
export function useApi(): ApiClient {
  return useAuth().api;
}
