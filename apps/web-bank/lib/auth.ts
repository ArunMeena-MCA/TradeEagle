/**
 * Authentication seam for the examiner workbench.
 *
 * Today (AUTH_MODE=dev) we obtain an HS256 token from `POST /auth/dev-token` and keep it in
 * localStorage. Everything else in the app only talks to the functions exported here
 * (`getAccessToken`, `loginWithDevToken`, `logout`) and to `AuthProvider` in `auth-context.tsx`.
 *
 * ---------------------------------------------------------------------------------------------
 * Keycloak OIDC (production) — NOT IMPLEMENTED, planned shape:
 *   - Add `oidc-client-ts` and create a `UserManager` with
 *       authority  = `${NEXT_PUBLIC_OIDC_ISSUER}` (e.g. https://kc.example.com/realms/tradeeagle)
 *       client_id  = `${NEXT_PUBLIC_OIDC_CLIENT_ID}` (public client, PKCE S256)
 *       redirect_uri = `${origin}/auth/callback`, response_type = "code", scope = "openid profile email"
 *       automaticSilentRenew = true
 *   - `startLogin()`  -> `userManager.signinRedirect({ state: { next } })`
 *   - `/auth/callback` page -> `userManager.signinRedirectCallback()` then router.replace(state.next)
 *   - `getAccessToken()` -> `(await userManager.getUser())?.access_token` (refreshing if expired)
 *   - `logout()` -> `userManager.signoutRedirect()`
 *   Keep tokens in memory / session storage managed by oidc-client-ts, never in localStorage.
 *   Roles come from the access token (`realm_access.roles`); the API is the source of truth (/me).
 * ---------------------------------------------------------------------------------------------
 */
import type { ApiClient, DevTokenRequest, Role } from "@tradeeagle/api-client";

export type AuthMode = "dev" | "oidc";
export const AUTH_MODE: AuthMode = process.env.NEXT_PUBLIC_AUTH_MODE === "oidc" ? "oidc" : "dev";

const TOKEN_KEY = "tradeeagle.bank.access_token";

interface JwtClaims {
  exp?: number;
  sub?: string;
  email?: string;
  roles?: Role[];
  [k: string]: unknown;
}

export function decodeJwt(token: string): JwtClaims | null {
  try {
    const part = token.split(".")[1];
    if (!part) return null;
    const json = atob(part.replace(/-/g, "+").replace(/_/g, "/").padEnd(Math.ceil(part.length / 4) * 4, "="));
    return JSON.parse(json) as JwtClaims;
  } catch {
    return null;
  }
}

export function isExpired(token: string, skewSeconds = 30): boolean {
  const exp = decodeJwt(token)?.exp;
  if (!exp) return false;
  return exp * 1000 <= Date.now() + skewSeconds * 1000;
}

function storage(): Storage | null {
  try {
    return typeof window === "undefined" ? null : window.localStorage;
  } catch {
    return null;
  }
}

/** Returns a valid (non-expired) access token or null. */
export function getAccessToken(): string | null {
  const s = storage();
  const token = s?.getItem(TOKEN_KEY) ?? null;
  if (token && isExpired(token)) {
    s?.removeItem(TOKEN_KEY);
    return null;
  }
  return token;
}

export function storeAccessToken(token: string): void {
  storage()?.setItem(TOKEN_KEY, token);
}

export function clearAccessToken(): void {
  storage()?.removeItem(TOKEN_KEY);
}

/** Dev login: exchanges email + roles for a dev token and stores it. */
export async function loginWithDevToken(api: ApiClient, req: DevTokenRequest): Promise<string> {
  if (AUTH_MODE !== "dev") throw new Error("Dev login is disabled (NEXT_PUBLIC_AUTH_MODE is not 'dev')");
  const res = await api.devToken(req);
  storeAccessToken(res.access_token);
  return res.access_token;
}

/** OIDC entry point — placeholder for the Keycloak integration described above. */
export async function startOidcLogin(): Promise<never> {
  throw new Error("OIDC login is not implemented yet (see apps/web-bank/lib/auth.ts)");
}

export function logout(): void {
  clearAccessToken();
  // OIDC: userManager.signoutRedirect()
}
