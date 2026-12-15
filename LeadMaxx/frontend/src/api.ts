export interface Profile {
  id: string;
  workspace_id: string;
  workspace_name: string;
  role: string;
  currency: string;
  timezone: string;
  permissions: string[];
}

export interface Lead {
  id: string;
  name: string;
  funnel_stage: string;
  email: string | null;
  job_title: string | null;
}

export interface LeadPage {
  items: Lead[];
  limit: number;
  next_offset: number | null;
}

export async function request<T>(token: string, path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  headers.set("Authorization", `Bearer ${token}`);
  const response = await fetch(`/api/v1${path}`, { ...options, headers, cache: "no-store" });
  return readJson<T>(response);
}

export async function requestDemo<T>(path: string, signal?: AbortSignal): Promise<T> {
  return readJson<T>(await fetch(`/api/v1/demo${path}`, { signal, cache: "no-store" }));
}

async function readJson<T>(response: Response): Promise<T> {
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    if (typeof body?.detail === "string" && response.status !== 401) throw new Error(body.detail);
    throw new Error(response.status === 401 ? "Your session expired. Sign in again." : "The request could not be completed.");
  }
  return response.json() as Promise<T>;
}

export interface LeadDetail extends Lead {
  owner_actor_id: string | null;
  company: { name: string; normalized_domain: string | null; industry: string | null; size_band: string | null; enrichment_source: string | null } | null;
  touchpoints: { id: string; source: string; occurred_at: string; event_type: string; campaign: string | null; channel_type: string | null }[];
}

export async function exportLeads(token: string, parameters: URLSearchParams) {
  const response = await fetch(`/api/v1/leads/export?${parameters}`, {
    headers: { Authorization: `Bearer ${token}` },
    cache: "no-store",
  });
  if (!response.ok) throw new Error("The lead list could not be downloaded.");
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = "leadmaxx-leads.csv";
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export interface Score {
  score: number;
  classification: "good" | "bad";
  factors: Record<string, number>;
  missing: string[];
  scored_at: string;
}
