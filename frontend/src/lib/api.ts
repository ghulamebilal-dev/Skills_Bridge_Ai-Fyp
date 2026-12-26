export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1";

export interface User {
  id: string; email: string; full_name: string;
  role: "STUDENT" | "TEACHER" | "ADMIN" | "PSYCHOLOGIST" | "RESEARCHER";
  status: string; email_verified: boolean; phone?: string | null;
  avatar_url?: string | null; timezone: string;
  teacher_profile_id?: string; verification_status?: string;
  calm_mode?: boolean;
  student_profile?: { academic_level?: string; institution?: string; goals?: string };
  psychologist_profile?: {
    specialization?: string; bio?: string; license_number?: string;
    experience_years?: number; languages?: string; session_fee_pkr?: number;
    verification_status?: string;
  };
  researcher_profile?: {
    id: string; headline?: string; bio?: string; institution?: string;
    research_interests?: string[]; expertise?: string; languages?: string;
    experience_years?: number; verification_status?: string;
  };
}

export interface Service {
  id: string; teacher_id: string; kind: string; title: string; description: string;
  subject?: string | null; level_code?: string | null; price_pkr: number;
  duration_minutes: number; mode: string; status: string; teacher_name?: string;
  moderation_note?: string | null;
}

export interface Teacher {
  id: string; user_id: string; full_name: string; avatar_url?: string | null;
  headline?: string | null; bio?: string | null; qualifications?: string | null;
  experience_years: number; languages: string; teaching_mode: string; city?: string | null;
  trial_available: boolean; trial_duration_minutes: number; verification_status: string;
  rating_avg: number; rating_count: number; subjects: string[]; skills: string[];
  levels: string[]; min_price_pkr: number | null; services_count: number;
  is_favourite: boolean; email?: string;
  services?: Service[];
  availability?: { id: string; weekday: number; start_time: string; end_time: string; timezone: string }[];
  reviews?: { id: string; rating: number; comment?: string; created_at: string }[];
  credentials?: { id: string; title: string; status: string; original_filename: string; review_note?: string }[];
}

const TOKEN_KEY = "skillbridge_access_token";
const REFRESH_KEY = "skillbridge_refresh_token";

/** remember=true keeps the session in localStorage; false = sessionStorage
 * only, so closing the tab signs the user out ("Remember me" checkbox). */
export function saveTokens(access: string, refresh: string, remember = true) {
  const store = remember ? localStorage : sessionStorage;
  const other = remember ? sessionStorage : localStorage;
  store.setItem(TOKEN_KEY, access);
  store.setItem(REFRESH_KEY, refresh);
  other.removeItem(TOKEN_KEY);
  other.removeItem(REFRESH_KEY);
}
export function clearTokens() {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(REFRESH_KEY);
  sessionStorage.removeItem(TOKEN_KEY);
  sessionStorage.removeItem(REFRESH_KEY);
}
export function getToken() {
  return typeof window === "undefined" ? null
    : localStorage.getItem(TOKEN_KEY) ?? sessionStorage.getItem(TOKEN_KEY);
}
export function getRefreshToken() {
  return typeof window === "undefined" ? null
    : localStorage.getItem(REFRESH_KEY) ?? sessionStorage.getItem(REFRESH_KEY);
}
export function tokensRemembered() {
  return typeof window !== "undefined" && !!localStorage.getItem(TOKEN_KEY);
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) { super(message); this.status = status; }
}

async function parseError(res: Response): Promise<string> {
  try {
    const data = await res.json();
    if (typeof data.detail === "string") return data.detail;
    if (Array.isArray(data.detail)) return data.detail.map((d: { msg?: string }) => d.msg).join("; ");
    if (data.detail && typeof data.detail === "object") {
      const d = data.detail as { message?: string; problems?: string[];
        missing_prerequisites?: { title: string }[]; detail?: string };
      const parts = [d.message ?? d.detail ?? `Request failed (${res.status})`];
      if (d.problems?.length) parts.push(d.problems.join("; "));
      if (d.missing_prerequisites?.length)
        parts.push(`Missing: ${d.missing_prerequisites.map((m) => m.title).join(", ")}`);
      return parts.join(" — ");
    }
    return `Request failed (${res.status})`;
  } catch { return `Request failed (${res.status})`; }
}

export async function api<T>(path: string, options: RequestInit = {}, retry = true): Promise<T> {
  const headers = new Headers(options.headers);
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (options.body && !(options.body instanceof FormData)) headers.set("Content-Type", "application/json");
  const res = await fetch(`${API_URL}${path}`, { ...options, headers, credentials: "include" });
  // Refresh-and-retry on 401, except for the credential endpoints themselves.
  // (/auth/me must be included: otherwise an expired access token logs the
  // user out on reload even though their refresh token is still valid.)
  const noRefresh = ["/auth/login", "/auth/register", "/auth/refresh", "/auth/logout",
    "/auth/forgot-password", "/auth/reset-password", "/auth/verify-email"];
  if (res.status === 401 && retry && getRefreshToken() && !noRefresh.some((p) => path.startsWith(p))) {
    const refreshed = await fetch(`${API_URL}/auth/refresh`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: getRefreshToken() }),
      credentials: "include",
    });
    if (refreshed.ok) {
      const data = await refreshed.json();
      saveTokens(data.access_token, data.refresh_token, tokensRemembered());
      return api<T>(path, options, false);
    }
    clearTokens();
  }
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json() as Promise<T>;
}

export const pkr = (n: number) => `PKR ${n.toLocaleString("en-PK")}`;
export const LEVELS = [
  { code: "MATRIC", label: "Matric" }, { code: "INTERMEDIATE", label: "Intermediate" },
  { code: "BS", label: "BS" }, { code: "MPHIL_MS", label: "MPhil/MS" }, { code: "PHD", label: "PhD" },
];
export const levelLabel = (code?: string | null) =>
  LEVELS.find((l) => l.code === code)?.label ?? code ?? "";

/* Blueprint v2 typed endpoints (Section 5) used by the new public pages. */
export interface CrisisContact {
  id?: string; name: string; phone?: string | null; detail?: string | null;
  url?: string | null; kind?: string | null;
}
export const getCrisisContacts = () =>
  api<{ items?: CrisisContact[]; contacts?: CrisisContact[]; note?: string }>("/crisis-contacts");
export interface CertificateVerification {
  valid?: boolean; holder_name?: string; event_title?: string;
  issued_at?: string; code?: string; detail?: string;
}
export const verifyCertificate = (code: string) =>
  api<CertificateVerification>(`/certificates/${encodeURIComponent(code)}/verify`);
export const verifyEmailToken = (token: string) =>
  api<{ detail: string }>("/auth/verify-email", {
    method: "POST", body: JSON.stringify({ token }),
  });
export const resetPasswordWithToken = (token: string, newPassword: string) =>
  api<{ detail: string }>("/auth/reset-password", {
    method: "POST", body: JSON.stringify({ token, new_password: newPassword }),
  });
export const verify2fa = (code: string, challengeToken?: string) =>
  api<{ access_token: string; refresh_token: string }>("/auth/2fa/verify", {
    method: "POST",
    body: JSON.stringify({ code, ...(challengeToken ? { challenge_token: challengeToken } : {}) }),
  });
