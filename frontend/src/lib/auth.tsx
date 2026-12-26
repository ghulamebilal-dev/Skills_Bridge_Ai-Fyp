"use client";
import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, clearTokens, getRefreshToken, getToken, saveTokens, type User } from "./api";

export interface RegisterResult {
  user: User;
  /** True only when the server actually sent mail via SMTP. */
  verificationEmailSent: boolean;
  /** True when the email was accepted into the reliable delivery queue. */
  verificationEmailQueued: boolean;
  /** Present only in dev (EXPOSE_DEV_TOKENS=true, no SMTP). */
  devVerificationToken?: string;
}

interface AuthState {
  user: User | null; loading: boolean;
  login: (email: string, password: string, remember?: boolean) => Promise<User>;
  completeTwoFactor: (code: string, challengeToken: string, remember?: boolean) => Promise<User>;
  register: (data: { email: string; password: string; full_name: string; role: string }) => Promise<User>;
  registerDetailed: (data: { email: string; password: string; full_name: string; role: string }) => Promise<RegisterResult>;
  logout: () => Promise<void>; refreshUser: () => Promise<void>;
}

const Ctx = createContext<AuthState | null>(null);

/** Role dashboard home (Phase 01: one dashboard per role). */
export function dashboardPath(user: Pick<User, "role">) {
  return user.role === "ADMIN" ? "/admin"
    : user.role === "TEACHER" ? "/expert"
    : user.role === "PSYCHOLOGIST" ? "/psychologist"
    : user.role === "RESEARCHER" ? "/researcher"
    : "/student";
}

/** Multi-step onboarding route for a role (admins have no public onboarding). */
export function onboardingPath(user: User) {
  return user.role === "ADMIN" ? "/admin" : `/signup/${user.role.toLowerCase()}?resume=1`;
}

export function onboardingIncomplete(user: User): boolean {
  if (user.role === "ADMIN" || user.role === "RESEARCHER") return false;
  if (typeof window !== "undefined") {
    try {
      const raw = localStorage.getItem(`skillbridge_onboarding_draft_${user.role}`);
      if (raw) {
        const draft = JSON.parse(raw) as { completed?: boolean };
        if (!draft.completed) return true;
      }
    } catch { /* unreadable draft: fall through to profile heuristic */ }
  }
  if (user.role === "STUDENT") return !user.student_profile?.academic_level;
  if (user.role === "TEACHER") return !user.verification_status || user.verification_status === "PENDING";
  return false;
}

/** Phase 03: a brand-new student (no academic profile yet) is routed into
 * onboarding after first login; Skip for Now returns to the dashboard and
 * onboarding can be resumed anytime. Everyone else goes to their dashboard. */
export function postLoginPath(user: User) {
  if (user.role === "STUDENT" && !user.student_profile?.academic_level) {
    return "/student/onboarding";
  }
  return dashboardPath(user);
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const router = useRouter();

  const refreshUser = useCallback(async () => {
    if (!getToken()) { setUser(null); setLoading(false); return; }
    try { setUser(await api<User>("/auth/me")); }
    catch { clearTokens(); setUser(null); }
    finally { setLoading(false); }
  }, []);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      if (!getToken()) { if (!cancelled) { setUser(null); setLoading(false); } return; }
      try {
        const me = await api<User>("/auth/me");
        if (!cancelled) setUser(me);
      } catch {
        clearTokens();
        if (!cancelled) setUser(null);
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => { cancelled = true; };
  }, []);

  const finishLogin = async (access: string, refresh: string, remember: boolean) => {
    saveTokens(access, refresh, remember);
    const me = await api<User>("/auth/me");
    setUser(me);
    return me;
  };

  const login = async (email: string, password: string, remember = true) => {
    const data = await api<{
      access_token?: string; refresh_token?: string;
      requires_2fa?: boolean; challenge_token?: string; dev_2fa_code?: string;
    }>("/auth/login", { method: "POST", body: JSON.stringify({ email, password }) });
    if (data.requires_2fa || !data.access_token || !data.refresh_token) {
      const err = new Error("Two-factor verification required") as Error & {
        requires2fa?: boolean; challengeToken?: string; devCode?: string;
      };
      err.requires2fa = true;
      err.challengeToken = data.challenge_token;
      err.devCode = data.dev_2fa_code;
      throw err;
    }
    return finishLogin(data.access_token, data.refresh_token, remember);
  };

  const completeTwoFactor = async (code: string, challengeToken: string, remember = true) => {
    const data = await api<{ access_token: string; refresh_token: string }>(
      "/auth/2fa/verify", {
        method: "POST",
        body: JSON.stringify({ code, challenge_token: challengeToken }),
      });
    return finishLogin(data.access_token, data.refresh_token, remember);
  };

  const registerDetailed = async (
    payload: { email: string; password: string; full_name: string; role: string },
  ): Promise<RegisterResult> => {
    const data = await api<{
      user: User;
      verification_email_sent?: boolean;
      verification_email_queued?: boolean;
      dev_email_verification_token?: string;
    }>("/auth/register", { method: "POST", body: JSON.stringify(payload) });
    clearTokens();
    setUser(null);
    return {
      user: data.user,
      verificationEmailSent: !!data.verification_email_sent,
      verificationEmailQueued: !!data.verification_email_queued,
      devVerificationToken: data.dev_email_verification_token,
    };
  };

  const register = async (payload: { email: string; password: string; full_name: string; role: string }) =>
    (await registerDetailed(payload)).user;

  const logout = async () => {
    try {
      await api("/auth/logout", { method: "POST", body: JSON.stringify({ refresh_token: getRefreshToken() ?? "" }) });
    } catch { /* token may already be invalid */ }
    clearTokens(); setUser(null); router.push("/");
  };

  return (
    <Ctx.Provider value={{
      user, loading, login, completeTwoFactor, register, registerDetailed,
      logout, refreshUser,
    }}>{children}</Ctx.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}

export function RequireRole({ roles, children }: { roles: User["role"][]; children: React.ReactNode }) {
  const { user, loading } = useAuth();
  const router = useRouter();
  useEffect(() => {
    if (loading) return;
    if (!user) router.push("/login");
    // Wrong role: send them to their own dashboard, not into a login loop.
    else if (!roles.includes(user.role)) router.push(dashboardPath(user));
  }, [loading, user, roles, router]);
  if (loading) {
    return (
      <div className="sb-navy-bg flex min-h-[60vh] items-center justify-center text-white" role="status">
        <span className="flex items-center gap-3">
          <span className="h-6 w-6 animate-spin rounded-full border-2 border-cyan-400/30 border-t-[#00c2ff]" />
          Loading your dashboard…
        </span>
      </div>
    );
  }
  if (!user || !roles.includes(user.role)) return null;
  return <>{children}</>;
}
