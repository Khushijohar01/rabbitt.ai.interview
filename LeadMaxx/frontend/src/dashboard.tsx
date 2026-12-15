import { useEffect, useState } from "react";

import { request, requestDemo } from "./api";
import { RevenueChart } from "./revenue-chart";

interface Metrics {
  spend: string;
  pipeline: string;
  won_revenue: string;
  leads: number;
  good_leads: number | null;
  cost_per_lead: string | null;
  cost_per_good_lead: string | null;
  revenue_multiple: number | null;
}

interface Cohort {
  month: string;
  campaign: string;
  spend: string;
  cumulative_won_revenue: string[];
  payback_month: number | null;
  observation_months: number;
  status: string;
}

interface Report {
  currency: string;
  date_from: string;
  date_to: string;
  as_of: string;
  model: string;
  totals: Metrics;
  groups: (Metrics & { key: string; label: string })[];
  funnel: Record<string, number>;
  timeline: (Metrics & { month: string })[];
  cohorts: Cohort[];
  insights: { channel: string; title: string; estimate: string; basis: string; action: string }[];
  unattributed: Metrics;
}

function dashboardRequest<T>(token: string | undefined, path: string, signal: AbortSignal): Promise<T> {
  return token ? request<T>(token, path, { signal }) : requestDemo<T>(path, signal);
}

export function Dashboard({ token, revision = 0 }: { token?: string; revision?: number }) {
  const guest = token === undefined;
  const [report, setReport] = useState<Report>();
  const [query, setQuery] = useState(new URLSearchParams());
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [cohortIndex, setCohortIndex] = useState(0);
  const [campaigns, setCampaigns] = useState<{ id: string; name: string; source: string }[]>([]);

  useEffect(() => {
    const controller = new AbortController();
    dashboardRequest<{ items: typeof campaigns }>(token, "/campaigns", controller.signal)
      .then((result) => setCampaigns(result.items))
      .catch((error: Error) => { if (!controller.signal.aborted) setError(error.message); });
    return () => controller.abort();
  }, [token, revision]);

  useEffect(() => {
    const controller = new AbortController();
    dashboardRequest<Report>(token, `/overview?${query}`, controller.signal)
      .then((result) => {
        setReport(result);
        setCohortIndex(0);
        setError("");
      })
      .catch((error: Error) => {
        if (!controller.signal.aborted) setError(error.message);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [query, token, revision]);

  const currency = new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: report?.currency ?? "INR",
    maximumFractionDigits: 2,
  });
  const money = (amount: string | null) => amount === null ? "—" : currency.format(Number(amount));
  const cohort = report?.cohorts[cohortIndex];
  const funnelMax = Math.max(1, ...Object.values(report?.funnel ?? {}));
  const month = (date: string) => new Intl.DateTimeFormat("en", { month: "short", year: "numeric", timeZone: "UTC" }).format(new Date(date));
  const stages: Record<string, string> = { TOFU: "Top of funnel", MOFU: "Middle of funnel", BOFU: "Bottom of funnel" };

  return (
    <section className="revenue-overview" id="overview" aria-labelledby="overview-heading">
      <header className="report-header">
        <div>
          <h2 id="overview-heading">Revenue overview</h2>
          <p>Track spend, qualified leads, and revenue from won deals.</p>
        </div>
        {report && <span className="report-pill">{month(report.date_from)} – {month(new Date(Date.parse(report.date_to) - 86400000).toISOString())}</span>}
      </header>
      <form className="report-filters" onSubmit={(event) => {
        event.preventDefault();
        const parameters = new URLSearchParams();
        for (const [key, value] of new FormData(event.currentTarget)) {
          if (value) parameters.set(key, String(value));
        }
        setLoading(true);
        setQuery(parameters);
      }}>
        <label>From <input name="date_from" type="date" defaultValue={guest ? "2026-01-01" : undefined} /></label>
        <label>Through (exclusive) <input name="date_to" type="date" defaultValue={guest ? "2026-12-01" : undefined} /></label>
        <label>Attribution <select name="model"><option value="first_touch">First touch</option><option value="last_touch">Last touch</option><option value="multi_touch">Linear multi-touch</option></select></label>
        <label>Group by <select name="breakdown"><option value="channel">Channel</option><option value="campaign">Campaign</option><option value="industry">Industry</option></select></label>
        <label>Channel <select name="channel"><option value="">All</option><option value="meta_ads">Meta Ads</option><option value="google_ads">Google Ads</option><option value="linkedin_ads">LinkedIn Ads</option><option value="website_forms">Website forms</option><option value="offline_events">Offline events</option></select></label>
        <label>Campaign <select name="campaign_id"><option value="">All</option>
          {campaigns.map((campaign) => <option key={campaign.id} value={campaign.id}>{campaign.name} · {campaign.source.replaceAll("_", " ")}</option>)}
        </select></label>
        <label>Industry <input name="industry" maxLength={120} /></label>
        <button disabled={loading}>{loading ? "Loading…" : "Apply filters"}</button>
      </form>
      {error && <p role="alert">{error}</p>}
      {!report && !error && <p>Loading report…</p>}
      {report && (
        <>
          <dl className="metrics revenue-metrics">
            <div className="featured-metric"><dt>Booked revenue</dt><dd>{money(report.totals.won_revenue)}</dd></div>
            <div><dt>Marketing spend</dt><dd>{money(report.totals.spend)}</dd></div>
            <div><dt>Revenue / spend</dt><dd>{report.totals.revenue_multiple === null ? "—" : `${report.totals.revenue_multiple.toFixed(2)}×`}</dd></div>
            <div><dt>Open pipeline</dt><dd>{money(report.totals.pipeline)}</dd></div>
            <div><dt>Unique leads</dt><dd>{report.totals.leads.toLocaleString("en-IN")}</dd></div>
            <div><dt>Qualified leads</dt><dd>{report.totals.good_leads ?? "—"}</dd></div>
          </dl>
          <div className="report-grid" id="trends">
            <article className="report-panel">
              <h3>Monthly booked revenue</h3>
              {report.timeline.length ? (
                <>
                  <RevenueChart points={report.timeline} currency={report.currency} />
                  <details>
                    <summary>View monthly figures</summary>
                    <div className="table-scroll">
                      <table>
                        <thead><tr><th scope="col">Month</th><th scope="col">Spend</th><th scope="col">Won revenue</th></tr></thead>
                        <tbody>{report.timeline.map((row) => (
                          <tr key={row.month}><td>{month(row.month)}</td><td>{money(row.spend)}</td><td>{money(row.won_revenue)}</td></tr>
                        ))}</tbody>
                      </table>
                    </div>
                  </details>
                </>
              ) : <p>No report data in this period.</p>}
            </article>
            <article className="report-panel funnel">
              <h3>Acquisition funnel</h3>
              <dl>
                {Object.entries(report.funnel).map(([stage, count]) => (
                  <div key={stage}>
                    <dt>{stages[stage] ?? stage}</dt><dd>{count.toLocaleString("en-IN")}</dd>
                    <meter aria-label={stages[stage] ?? stage} min={0} max={funnelMax} value={count} />
                  </div>
                ))}
              </dl>
            </article>
          </div>
          <article className="report-panel report-detail" id="attribution">
          <h3>Attribution breakdown</h3>
          <p>Spend uses transaction dates, and booked revenue uses deal close dates. Open pipeline is observed as of {new Date(report.as_of).toLocaleDateString()}.</p>
          {report.groups.length > 0 && (
            <div className="table-scroll"><table>
              <thead><tr><th scope="col">Group</th><th scope="col">Spend</th><th scope="col">Acquired leads</th><th scope="col">Open pipeline</th><th scope="col">Won revenue</th></tr></thead>
              <tbody>{report.groups.map((group) => <tr key={group.key}><td>{group.label}</td><td>{money(group.spend)}</td><td>{group.leads}</td><td>{money(group.pipeline)}</td><td>{money(group.won_revenue)}</td></tr>)}</tbody>
            </table></div>
          )}
          <p>Unattributed booked revenue: {money(report.unattributed.won_revenue)}.</p>
          </article>
          <article className="report-panel report-detail" id="recovery">
          <h3>Cohort revenue recovery</h3>
          {cohort ? (
            <>
              <label>Cohort <select value={cohortIndex} onChange={(event) => setCohortIndex(Number(event.target.value))}>
                {report.cohorts.map((item, index) => <option key={index} value={index}>{item.month.slice(0, 7)} · {item.campaign}</option>)}
              </select></label>
              <p>{money(cohort.spend)} spend · {cohort.status === "zero_spend" ? "No spend" : cohort.payback_month === null ? `Recovery not reached after ${cohort.observation_months} months` : `Recovery reached in month ${cohort.payback_month}`}</p>
              <table><thead><tr><th scope="col">Months elapsed</th><th scope="col">Cumulative booked revenue</th></tr></thead>
                <tbody>{cohort.cumulative_won_revenue.map((amount, elapsed) => <tr key={elapsed}><td>{elapsed}</td><td>{money(amount)}</td></tr>)}</tbody>
              </table>
            </>
          ) : <p>No spend cohort matches this period and filters.</p>}
          </article>
          <article className="report-panel report-detail" id="insights">
          <h3>Insights by estimated exposure</h3>
          {report.insights.length > 0 ? (
            <ul>{report.insights.map((insight) => <li key={insight.channel}>
              <strong>{insight.title}</strong><p>{money(insight.estimate)}. {insight.basis}. {insight.action}</p>
            </li>)}</ul>
          ) : <p>No mature spend cohorts with unrecovered revenue.</p>}
          </article>
        </>
      )}
    </section>
  );
}
