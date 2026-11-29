import type { ModelStatus, Submission, TokenResponse, User } from "./types";

const API_BASE = import.meta.env.VITE_API_BASE ?? "";

async function requestJson<T>(path: string, init: RequestInit = {}, token?: string | null): Promise<T> {
  const headers = new Headers(init.headers);
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  const resp = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (resp.status === 204) {
    return undefined as T;
  }
  let data: unknown = null;
  try {
    data = await resp.json();
  } catch {
    // Non-JSON response
  }
  if (!resp.ok) {
    const detail =
      data && typeof data === "object" && "detail" in data && typeof (data as { detail: unknown }).detail === "string"
        ? (data as { detail: string }).detail
        : `Request failed (HTTP ${resp.status}).`;
    throw new Error(detail);
  }
  return data as T;
}

export const api = {
  register(email: string, full_name: string, password: string): Promise<TokenResponse> {
    return requestJson<TokenResponse>("/api/auth/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, full_name, password }),
    });
  },

  login(email: string, password: string): Promise<TokenResponse> {
    return requestJson<TokenResponse>("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
    });
  },

  me(token: string): Promise<User> {
    return requestJson<User>("/api/auth/me", {}, token);
  },

  modelStatus(token: string): Promise<ModelStatus> {
    return requestJson<ModelStatus>("/api/model/status", {}, token);
  },

  uploadBatch(token: string, files: File[], consentGiven: boolean, submitterNote: string): Promise<Submission[]> {
    const form = new FormData();
    files.forEach((f) => form.append("files", f));
    form.append("consent_given", String(consentGiven));
    form.append("submitter_note", submitterNote);
    return requestJson<Submission[]>("/api/submissions", { method: "POST", body: form }, token);
  },

  listSubmissions(token: string, q = "", status = "all"): Promise<Submission[]> {
    const params = new URLSearchParams();
    if (q.trim()) params.set("q", q.trim());
    if (status !== "all") params.set("status", status);
    const qs = params.toString();
    return requestJson<Submission[]>(`/api/submissions${qs ? `?${qs}` : ""}`, {}, token);
  },

  adminListSubmissions(token: string, q = "", status = "all"): Promise<Submission[]> {
    const params = new URLSearchParams();
    if (q.trim()) params.set("q", q.trim());
    if (status !== "all") params.set("status", status);
    const qs = params.toString();
    return requestJson<Submission[]>(`/api/admin/submissions${qs ? `?${qs}` : ""}`, {}, token);
  },

  predict(token: string, submissionId: string, threshold: number, signal?: AbortSignal): Promise<Submission> {
    return requestJson<Submission>(
      `/api/submissions/${submissionId}/predict`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ threshold }),
        signal,
      },
      token
    );
  },

  deleteSubmission(token: string, submissionId: string): Promise<void> {
    return requestJson<void>(`/api/submissions/${submissionId}`, { method: "DELETE" }, token);
  },

  async fetchImageBlobUrl(token: string, submissionId: string, signal?: AbortSignal): Promise<string> {
    const resp = await fetch(`${API_BASE}/api/submissions/${submissionId}/image`, {
      headers: { Authorization: `Bearer ${token}` },
      signal,
    });
    if (!resp.ok) {
      throw new Error(`Could not load image (HTTP ${resp.status}).`);
    }
    const blob = await resp.blob();
    return URL.createObjectURL(blob);
  },
};
