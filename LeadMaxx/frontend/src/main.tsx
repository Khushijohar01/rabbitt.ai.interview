import type { User } from "oidc-client-ts";
import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";

import { exportLeads, request, requestDemo } from "./api";
import type { LeadDetail, LeadPage, Profile, Score } from "./api";
import { currentLogin, identity, startSignIn } from "./auth";
import { Imports } from "./imports";
import { Dashboard } from "./dashboard";
import { Planner } from "./planner";
import { PromptWorkspace } from "./prompt";
import { AgentAccess, CrmOperations, SalesScoreboard } from "./operations";
import { Learning } from "./learning";
import "./styles.css";

const statusLabels = {
  checking: "Checking service availability…",
  ready: "Service ready",
  unavailable: "Service unavailable",
};

function SystemStatus() {
  const [attempt, setAttempt] = useState(0);
  const [status, setStatus] = useState<keyof typeof statusLabels>("checking");

  useEffect(() => {
    const controller = new AbortController();
    const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(5000)]);

    async function checkReadiness() {
      try {
        const response = await fetch("/health/ready", { cache: "no-store", signal });
        const ready = response.ok && (await response.json())?.status === "ok";
        if (!controller.signal.aborted) {
          setStatus(ready ? "ready" : "unavailable");
        }
      } catch {
        if (!controller.signal.aborted) {
          setStatus("unavailable");
        }
      }
    }

    void checkReadiness();
    return () => controller.abort();
  }, [attempt]);

  return (
    <section aria-labelledby="status-heading">
        <h2 id="status-heading">System status</h2>
        <p role="status" className={status}>{statusLabels[status]}</p>
        <button
          type="button"
          disabled={status === "checking"}
          onClick={() => {
            setStatus("checking");
            setAttempt((previous) => previous + 1);
          }}
        >
          Check again
        </button>
    </section>
  );
}

const roles: Record<string, string> = {
  cro: "Chief Revenue Officer",
  marketing_ops: "Marketing Operations",
  sales_rep: "Sales Representative",
};

function Workspace({ session }: { session: User }) {
  const [profile, setProfile] = useState<Profile>();
  const [leads, setLeads] = useState<LeadPage>();
  const [error, setError] = useState("");
  const [offset, setOffset] = useState(0);
  const [filters, setFilters] = useState(new URLSearchParams());
  const [revision, setRevision] = useState(0);
  const [lead, setLead] = useState<LeadDetail>();
  const [score, setScore] = useState<Score>();
  const canEdit = profile?.permissions.includes("leads:write");
  const [owners, setOwners] = useState<{ id: string; name: string }[]>([]);
  useEffect(() => {
    if (!canEdit) return;
    const controller = new AbortController();
    request<{ items: typeof owners }>(session.access_token, "/sales/actors", { signal: controller.signal })
      .then((result) => setOwners(result.items))
      .catch((error: Error) => { if (!controller.signal.aborted) setError(error.message); });
    return () => controller.abort();
  }, [session, canEdit]);
  const refresh = () => setRevision((previous) => previous + 1);

  async function showLead(id: string) {
    try {
      setLead(await request<LeadDetail>(session.access_token, `/leads/${id}`));
      setScore(await request<Score>(session.access_token, `/leads/${id}/score`).catch(() => undefined));
    } catch (error) {
      setError(error instanceof Error ? error.message : "Lead could not be loaded.");
    }
  }

  async function patchLead(id: string, change: { funnel_stage?: string; owner_actor_id?: string | null }) {
    try {
      await request(session.access_token, `/leads/${id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(change),
      });
      await showLead(id);
      refresh();
    } catch (error) {
      setError(error instanceof Error ? error.message : "Lead could not be updated.");
    }
  }

  useEffect(() => {
    const controller = new AbortController();
    request<Profile>(session.access_token, "/me", { signal: controller.signal })
      .then(setProfile)
      .catch((error: Error) => {
        if (!controller.signal.aborted) setError(error.message);
      });
    return () => controller.abort();
  }, [session]);

  useEffect(() => {
    const controller = new AbortController();
    const parameters = new URLSearchParams(filters);
    parameters.set("offset", String(offset));
    request<LeadPage>(session.access_token, `/leads?${parameters}`, { signal: controller.signal })
      .then(setLeads)
      .catch((error: Error) => {
        if (!controller.signal.aborted) setError(error.message);
      });
    return () => controller.abort();
  }, [session, offset, filters, revision]);

  return (
    <>
      <header className="workspace-header">
        <div>
          <h2>{profile?.workspace_name ?? "Workspace"}</h2>
          {profile && <p>{roles[profile.role] ?? profile.role}</p>}
        </div>
        <button
          onClick={() => {
            void identity.signoutRedirect().catch(() => setError("Sign-out is unavailable. Close this tab to clear the local session."));
          }}
        >
          Sign out
        </button>
      </header>
      {profile && (
        <nav className="workspace-nav" aria-label="Workspace navigation">
          {profile.permissions.includes("analytics:read") && <a href="#overview">Overview</a>}
          {profile.permissions.includes("analytics:read") && <a href="#prompts-heading">Ask about revenue</a>}
          {profile.permissions.includes("planner:read") && <a href="#planner-heading">Investment planner</a>}
          <a href="#leads-heading">Leads</a>
          {profile.permissions.includes("audit:read") && <a href="#agent-heading">Agent access</a>}
          {profile.permissions.includes("learning:write") && <a href="#learning-heading">Outcome learning</a>}
          {profile.permissions.includes("sales:read") && <a href="#sales-heading">Sales scoreboard</a>}
          {profile.permissions.includes("crm:sync") && <a href="#crm-heading">HubSpot</a>}
          {profile.permissions.includes("analytics:read") && <a href="#imports-heading">Connections</a>}
        </nav>
      )}
      {error && <p role="alert">{error}</p>}
      {profile?.permissions.includes("analytics:read") && <Dashboard token={session.access_token} revision={revision} />}
      {profile?.permissions.includes("analytics:read") && <PromptWorkspace token={session.access_token} />}
      {profile?.permissions.includes("planner:read") && <Planner token={session.access_token} currency={profile.currency} />}
      <section aria-labelledby="leads-heading">
        <h2 id="leads-heading">Leads</h2>
        <form onSubmit={(event) => {
          event.preventDefault();
          const data = new FormData(event.currentTarget);
          const parameters = new URLSearchParams();
          for (const [key, value] of data) if (value) parameters.set(key, String(value));
          setOffset(0);
          setFilters(parameters);
        }}>
          <label>Search <input name="search" maxLength={100} /></label>
          <label>Stage <select name="stage">
            <option value="">All</option><option>TOFU</option><option>MOFU</option><option>BOFU</option>
          </select></label>
          <button>Filter</button>
          {profile?.permissions.includes("leads:export") && (
            <button type="button" onClick={() => void exportLeads(session.access_token, filters).catch((error: Error) => setError(error.message))}>
              Download CSV
            </button>
          )}
        </form>
        {leads && leads.items.length > 0 ? (
          <table>
            <thead><tr><th scope="col">Name</th><th scope="col">Stage</th><th scope="col">Email</th></tr></thead>
            <tbody>
              {leads.items.map((lead) => (
                <tr key={lead.id}><td><button type="button" className="link-button" onClick={() => void showLead(lead.id)}>{lead.name}</button></td><td>{lead.funnel_stage}</td><td>{lead.email ?? "—"}</td></tr>
              ))}
            </tbody>
          </table>
        ) : (
          <p>{leads ? "No leads to display." : "Loading leads…"}</p>
        )}
        {offset > 0 && <button onClick={() => setOffset(Math.max(0, offset - 25))}>Previous</button>}
        {leads && leads.next_offset !== null && (
          <button onClick={() => setOffset(leads.next_offset ?? 0)}>Next</button>
        )}
      </section>
      {lead && (
        <section aria-labelledby="lead-detail">
          <h2 id="lead-detail">{lead.name}</h2>
          <p>{lead.email ?? "Email unavailable"} · {lead.job_title ?? "Role unavailable"}</p>
          {lead.company && <p>{lead.company.name} · {lead.company.industry ?? "Industry unavailable"} · {lead.company.enrichment_source ?? "Source unavailable"}</p>}
          {canEdit ? (
            <label>Funnel stage <select value={lead.funnel_stage} onChange={(event) => void patchLead(lead.id, { funnel_stage: event.target.value })}>
              <option>TOFU</option><option>MOFU</option><option>BOFU</option>
            </select></label>
          ) : <p>Funnel stage: {lead.funnel_stage}</p>}
          {canEdit && (
            <label>Owner <select value={lead.owner_actor_id ?? ""} onChange={(event) => void patchLead(lead.id, { owner_actor_id: event.target.value || null })}>
              <option value="">Unassigned</option>
              {owners.map((owner) => <option key={owner.id} value={owner.id}>{owner.name}</option>)}
            </select></label>
          )}
          <h3>Lead score</h3>
          {score ? (
            <>
              <p>{score.score}/100 · {score.classification === "good" ? "Qualified" : "Unqualified"} · {new Date(score.scored_at).toLocaleDateString()}</p>
              <dl className="metrics">{Object.entries(score.factors).map(([factor, value]) => <div key={factor}><dt>{factor}</dt><dd>{value.toLocaleString("en-IN", { maximumFractionDigits: 2 })}</dd></div>)}</dl>
              {score.missing.length > 0 && <p>Missing inputs: {score.missing.join(", ")}.</p>}
            </>
          ) : <p>No score has been recorded for this lead.</p>}
          {canEdit && <button onClick={() => {
            void request<Score>(session.access_token, `/leads/${lead.id}/rescore`, { method: "POST" })
              .then((result) => { setScore(result); refresh(); })
              .catch((error: Error) => setError(error.message));
          }}>Rescore lead</button>}
          <h3>Touchpoint history</h3>
          {lead.touchpoints.length ? (
            <ol>{lead.touchpoints.map((touch) => (
              <li key={touch.id}>
                {new Date(touch.occurred_at).toLocaleString()} · {touch.event_type} · {touch.campaign ?? touch.source}
                {touch.channel_type && ` · ${touch.channel_type}`}
              </li>
            ))}</ol>
          ) : <p>No recorded touchpoints.</p>}
          <button onClick={() => setLead(undefined)}>Close lead details</button>
        </section>
      )}
      {profile?.permissions.includes("audit:read") && <AgentAccess token={session.access_token} revision={revision} />}
      {profile?.permissions.includes("learning:write") && <Learning token={session.access_token} onChange={refresh} />}
      {profile?.permissions.includes("sales:read") && <SalesScoreboard token={session.access_token} />}
      {profile?.permissions.includes("crm:sync") && (
        <CrmOperations token={session.access_token} canApprove={profile.permissions.includes("approvals:write")} selectedLead={lead?.id} />
      )}
      {profile?.permissions.includes("analytics:read") && (
        <Imports token={session.access_token} canImport={profile.permissions.includes("imports:write")} onCommit={refresh} />
      )}
    </>
  );
}

function App() {
  const [session, setSession] = useState<User | null>();
  const [error, setError] = useState("");
  const [guestEnabled, setGuestEnabled] = useState(false);
  const [exploring, setExploring] = useState(false);
  const [signingIn, setSigningIn] = useState(false);
  const embedded = window.self !== window.top;

  async function signIn() {
    setSigningIn(true);
    setError("");
    try {
      await startSignIn();
    } catch (error) {
      setError(error instanceof Error ? error.message : "Sign-in is unavailable. Try again or open the read-only demo.");
      setSigningIn(false);
    }
  }

  useEffect(() => {
    const controller = new AbortController();
    void requestDemo<{ enabled: boolean }>("/status", controller.signal)
      .then(({ enabled }) => setGuestEnabled(enabled))
      .catch(() => { /* Sign-in stays available when the demo service is unavailable. */ });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    let active = true;
    void currentLogin()
      .then((user) => {
        if (active) setSession(user && !user.expired ? user : null);
      })
      .catch(() => {
        if (active) {
          setSession(null);
          setError("Sign-in could not be completed.");
        }
      });
    const unsubscribe = identity.events.addAccessTokenExpired(() => {
      setSession(null);
      setError("Your session expired. Sign in again.");
    });
    return () => {
      active = false;
      unsubscribe();
    };
  }, []);

  useEffect(() => {
    const url = new URL(window.location.href);
    if (session !== null || embedded || !url.searchParams.has("sign-in")) return;
    url.searchParams.delete("sign-in");
    window.history.replaceState(null, "", url);
    void signIn();
  }, [session, embedded]);

  const signInAction = embedded ? (
    <a className="button secondary-action" href="/?sign-in=1" target="_blank" rel="noopener">Sign in</a>
  ) : (
    <button className="secondary-action" disabled={session === undefined || signingIn} onClick={() => void signIn()}>
      {signingIn ? "Opening sign-in…" : "Sign in"}
    </button>
  );

  const showDashboard = Boolean(session || exploring);
  return (
    <>
      <header className="top-bar" id="top">
        <div className="top-bar-inner">
          <a className="brand" href="#top" aria-label="LeadMaxx home"><span className="brand-mark" aria-hidden="true">L</span>LeadMaxx</a>
          {exploring && !session && (
            <div className="top-actions">
              <button className="quiet-action" onClick={() => { setExploring(false); setError(""); }}>Exit demo</button>
              {signInAction}
            </div>
          )}
        </div>
      </header>
      <div className={showDashboard ? "app-layout dashboard-layout" : "app-layout"}>
        {exploring && !session && (
          <aside className="dashboard-sidebar" aria-label="Demo navigation">
            <div className="sidebar-workspace">
              <strong>Northstar IT Services</strong>
              <span>Sample workspace</span>
            </div>
            <nav>
              <a href="#overview">Overview</a>
              <a href="#trends">Revenue trends</a>
              <a href="#attribution">Attribution</a>
              <a href="#recovery">Revenue recovery</a>
              <a href="#insights">Insights</a>
            </nav>
          </aside>
        )}
        <main className={exploring && !session ? "demo-main" : undefined}>
          {error && <p className="access-error" role="alert">{error}</p>}
          {session ? <Workspace session={session} /> : exploring ? (
            <>
              <div className="demo-context">Read-only demo · Synthetic data</div>
              <Dashboard />
            </>
          ) : (
            <section className="welcome-panel" aria-labelledby="access-heading">
              <div>
                <h1 id="access-heading">See what drives revenue.</h1>
                <p>Follow campaign spend through lead qualification and won deals. Compare attribution models and see where your marketing budget pays off.</p>
                <div className="access-actions">
                  {guestEnabled && <button onClick={() => { setExploring(true); setError(""); }}>Explore demo</button>}
                  {signInAction}
                </div>
                {guestEnabled && <p className="demo-note">The read-only demo uses synthetic data and needs no LeadMaxx account.</p>}
              </div>
            </section>
          )}
          <SystemStatus />
        </main>
      </div>
    </>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
