import { useEffect, useState } from "react";

import { request } from "./api";

interface Performance {
  id: string;
  name: string;
  kind: "ai" | "human";
  held_meetings: number;
  won_revenue: string;
  pipeline: string;
  observed_cost: string | null;
  cost_per_meeting: string | null;
  report_missing: boolean;
  latest_update: { date: string; status: string; source: string; summary: string } | null;
}

interface Job {
  id: string;
  direction: "push" | "pull";
  status: string;
  attempts: number;
  last_error: string | null;
  result: { external_contact_id?: string; added?: number; updated?: number; unmapped?: number; next_cursor?: string };
}

export function SalesScoreboard({ token }: { token: string }) {
  const [data, setData] = useState<{ items: Performance[]; currency: string }>();
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    request<{ items: Performance[]; currency: string }>(token, "/sales/scoreboard", { signal: controller.signal })
      .then(setData)
      .catch((error: Error) => {
        if (!controller.signal.aborted) setError(error.message);
      });
    return () => controller.abort();
  }, [token]);
  const formatter = new Intl.NumberFormat("en-IN", { style: "currency", currency: data?.currency ?? "INR" });
  const money = (value: string | null) => value === null ? "—" : formatter.format(Number(value));
  return (
    <section aria-labelledby="sales-heading">
      <h2 id="sales-heading">Sales scoreboard</h2>
      {error && <p role="alert">{error}</p>}
      {data?.items.length ? (
        <table>
          <thead><tr><th scope="col">Actor</th><th scope="col">Held meetings</th><th scope="col">Pipeline</th><th scope="col">Booked wins</th><th scope="col">Cost per meeting</th><th scope="col">Daily report</th></tr></thead>
          <tbody>{data.items.map((row) => (
            <tr key={row.id}>
              <td>{row.name} · {row.kind === "ai" ? "AI" : "Human"}</td><td>{row.held_meetings}</td>
              <td>{money(row.pipeline)}</td><td>{money(row.won_revenue)}</td><td>{money(row.cost_per_meeting)}</td>
              <td>
                {row.latest_update ? `${row.latest_update.date} · ${row.latest_update.status.replaceAll("_", " ")} · ${row.latest_update.source}` : "—"}
                {row.report_missing && <p>Latest update overdue.</p>}
              </td>
            </tr>
          ))}</tbody>
        </table>
      ) : <p>{data ? "No sales actors match this role." : "Loading sales activity…"}</p>}
    </section>
  );
}

export function CrmOperations({ token, canApprove, selectedLead }: {
  token: string;
  canApprove: boolean;
  selectedLead?: string;
}) {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [error, setError] = useState("");
  const [status, setStatus] = useState("");
  const [approval, setApproval] = useState("");
  const [lead, setLead] = useState("");
  const [busy, setBusy] = useState(false);
  const [pushKey, setPushKey] = useState<string>();
  const [pullKey, setPullKey] = useState<string>();

  async function refresh() {
    const result = await request<{ items: Job[] }>(token, "/crm/jobs");
    setJobs(result.items);
  }

  useEffect(() => {
    const controller = new AbortController();
    request<{ items: Job[] }>(token, "/crm/jobs", { signal: controller.signal })
      .then((result) => setJobs(result.items))
      .catch((error: Error) => {
        if (!controller.signal.aborted) setError(error.message);
      });
    return () => controller.abort();
  }, [token]);

  useEffect(() => {
    if (selectedLead) {
      setLead(selectedLead);
      setApproval("");
      setPushKey(undefined);
    }
  }, [selectedLead]);

  async function perform(action: () => Promise<void>) {
    setBusy(true);
    setError("");
    setStatus("");
    try {
      await action();
    } catch (error) {
      setError(error instanceof Error ? error.message : "CRM request failed.");
    } finally {
      setBusy(false);
    }
  }

  const post = <T,>(path: string, data: object) => request<T>(token, path, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data),
  });

  return (
    <section aria-labelledby="crm-heading">
      <h2 id="crm-heading">HubSpot jobs and approvals</h2>
      <form onSubmit={(event) => {
        event.preventDefault();
        if (!approval) return;
        const key = pushKey ?? crypto.randomUUID();
        setPushKey(key);
        void perform(async () => {
          const job = await post<Job>("/crm/push", { lead_id: lead, approval_id: approval, idempotency_key: key });
          setStatus(`Job ${job.id} is ${job.status}.`);
          setPushKey(undefined);
          await refresh();
        });
      }}>
        <label>Lead ID <input value={lead} onChange={(event) => { setLead(event.target.value); setApproval(""); setPushKey(undefined); }} required /></label>
        <label>Approval ID <input value={approval} onChange={(event) => { setApproval(event.target.value); setPushKey(undefined); }} /></label>
        {canApprove && <button disabled={busy || !lead} type="button" onClick={() => void perform(async () => {
          const result = await post<{ id: string }>("/approvals", { action: "crm.push", lead_id: lead });
          setApproval(result.id);
          setStatus("Approval issued for this lead. It expires after 15 minutes.");
        })}>Approve lead push</button>}
        <button disabled={busy || !approval} type="submit">Queue lead push</button>
      </form>
      <button disabled={busy} onClick={() => {
        const key = pullKey ?? crypto.randomUUID();
        setPullKey(key);
        void perform(async () => {
          const job = await post<Job>("/crm/sync", { idempotency_key: key });
          setStatus(`Job ${job.id} is ${job.status}.`);
          setPullKey(undefined);
          await refresh();
        });
      }}>Queue outcome sync</button>{" "}
      <button disabled={busy} onClick={() => void perform(refresh)}>Refresh jobs</button>
      {status && <p role="status">{status}</p>}
      {error && <p role="alert">{error}</p>}
      {jobs.length > 0 && (
        <table>
          <thead><tr><th scope="col">Direction</th><th scope="col">Status</th><th scope="col">Attempts</th><th scope="col">Details</th></tr></thead>
          <tbody>{jobs.map((job) => <tr key={job.id}>
            <td>{job.direction}</td><td>{job.status}</td><td>{job.attempts}</td>
            <td>{job.last_error ?? (job.result.external_contact_id ? `Contact ${job.result.external_contact_id}` : job.result.added !== undefined ? `${job.result.added} added, ${job.result.updated} updated, ${job.result.unmapped} unmapped` : "—")}</td>
          </tr>)}</tbody>
        </table>
      )}
    </section>
  );
}

interface AuditEntry {
  id: string;
  action: string;
  outcome: string;
  occurred_at: string;
}

export function AgentAccess({ token, revision }: { token: string; revision: number }) {
  const [items, setItems] = useState<AuditEntry[]>([]);
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    request<{ items: AuditEntry[] }>(token, "/audit", { signal: controller.signal })
      .then((result) => { setItems(result.items); setError(""); })
      .catch((error: Error) => { if (!controller.signal.aborted) setError(error.message); });
    return () => controller.abort();
  }, [token, revision]);
  return (
    <section aria-labelledby="agent-heading">
      <h2 id="agent-heading">Agent access and audit</h2>
      <p>JSON API <code>{window.location.origin}/agent/v1</code></p>
      <p>MCP <code>{window.location.origin}/mcp</code></p>
      <p>Use a scoped client credential from the workspace administrator. Request the <code>mcp</code> scope to connect to the MCP resource.</p>
      {error && <p role="alert">{error}</p>}
      {items.length > 0 && (
        <table>
          <thead><tr><th scope="col">Action</th><th scope="col">Outcome</th><th scope="col">Time</th></tr></thead>
          <tbody>{items.map((item) => <tr key={item.id}>
            <td>{item.action}</td><td>{item.outcome}</td><td>{new Date(item.occurred_at).toLocaleString()}</td>
          </tr>)}</tbody>
        </table>
      )}
    </section>
  );
}
