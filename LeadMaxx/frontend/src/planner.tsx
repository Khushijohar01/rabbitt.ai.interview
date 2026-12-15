import { useState } from "react";

import { request } from "./api";

interface Forecast {
  status: "estimated" | "insufficient_data";
  additional_leads: number;
  good_leads: number;
  expected_deals: number;
  expected_revenue: string;
  recovery_month: number | null;
  recovery_status: string;
  cohort_from: string;
  cohort_to: string;
  scenario_range: { conservative: string; optimistic: string };
  assumptions: { alpha: number };
  response_curve: { budget: string; additional_leads: number }[];
}

interface Recommendation {
  status: "estimated" | "insufficient_data";
  budget: string;
  expected_won_revenue: string;
  assumption: string;
  excluded_channels: string[];
  channels: {
    channel: string;
    baseline_quarter_spend: string;
    allocation: string;
    expected_won_revenue: string;
  }[];
}

const channels: Record<string, string> = {
  google_ads: "Google Ads",
  linkedin_ads: "LinkedIn Ads",
  meta_ads: "Meta Ads",
  website_forms: "Website forms",
  offline_events: "Offline events",
};

export function Planner({ token, currency }: { token: string; currency: string }) {
  const [forecast, setForecast] = useState<Forecast>();
  const [allocation, setAllocation] = useState<Recommendation>();
  const [error, setError] = useState("");
  const format = new Intl.NumberFormat("en-IN", { style: "currency", currency });
  const money = (value: string) => format.format(Number(value));

  async function submitForecast(data: FormData) {
    setError("");
    setForecast(undefined);
    try {
      const result = await request<Forecast>(token, "/planner/what-if", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ channel: data.get("channel"), additional_budget: data.get("budget"), scenario: data.get("scenario"), currency }),
      });
      setForecast(result);
    } catch (error) {
      setError(error instanceof Error ? error.message : "Forecast unavailable.");
    }
  }

  async function submitAllocation(data: FormData) {
    setError("");
    setAllocation(undefined);
    const channel = String(data.get("constraint_channel") ?? "");
    const minimum = String(data.get("minimum") ?? "");
    const cap = String(data.get("cap") ?? "");
    try {
      const result = await request<Recommendation>(token, "/planner/recommend", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          budget: data.get("budget"), currency,
          minimums: channel && minimum ? { [channel]: minimum } : {},
          caps: channel && cap ? { [channel]: cap } : {},
        }),
      });
      setAllocation(result);
    } catch (error) {
      setError(error instanceof Error ? error.message : "Allocation unavailable.");
    }
  }

  return (
    <section aria-labelledby="planner-heading">
      <h2 id="planner-heading">Investment planner</h2>
      {error && <p role="alert">{error}</p>}
      <h3>Monthly what-if</h3>
      <form onSubmit={(event) => {
        event.preventDefault();
        void submitForecast(new FormData(event.currentTarget));
      }}>
        <label>Channel <select name="channel">{Object.entries(channels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
        <label>Additional monthly budget ({currency}) <input name="budget" type="number" min={0} max={100000000} step={0.01} required /></label>
        <label>Scenario <select name="scenario"><option value="base">Base</option><option value="conservative">Conservative</option><option value="optimistic">Optimistic</option></select></label>
        <button>Estimate outcome</button>
      </form>
      {forecast?.status === "insufficient_data" && <p role="status">The selected channel has insufficient mature cohort data.</p>}
      {forecast?.status === "estimated" && (
        <div aria-live="polite">
          <dl className="metrics">
            <div><dt>Additional leads</dt><dd>{forecast.additional_leads.toFixed(1)}</dd></div>
            <div><dt>Qualified leads</dt><dd>{forecast.good_leads.toFixed(1)}</dd></div>
            <div><dt>Expected deals</dt><dd>{forecast.expected_deals.toFixed(1)}</dd></div>
            <div><dt>Expected booked revenue</dt><dd>{money(forecast.expected_revenue)}</dd></div>
          </dl>
          <p>Scenario range {money(forecast.scenario_range.conservative)} to {money(forecast.scenario_range.optimistic)}. Revenue recovery {forecast.recovery_status === "reached" ? `in month ${forecast.recovery_month}` : forecast.recovery_status === "not_applicable" ? "is undefined for zero additional budget" : "was not reached within observed time-to-win"}.</p>
          <table>
            <caption>Budget response</caption>
            <thead><tr><th scope="col">Additional spend</th><th scope="col">Expected incremental leads</th></tr></thead>
            <tbody>{forecast.response_curve.map((point) => <tr key={point.budget}>
              <td>{money(point.budget)}</td><td>
                <meter aria-label={`Leads for ${money(point.budget)} additional spend`} min={0}
                  max={Math.max(1, ...forecast.response_curve.map((row) => row.additional_leads))}
                  value={point.additional_leads} /> {point.additional_leads.toFixed(1)}
              </td>
            </tr>)}</tbody>
          </table>
          <p>Acquisition cohorts {forecast.cohort_from} to {forecast.cohort_to}. Diminishing returns assumption α {forecast.assumptions.alpha}. Outcomes are scenario estimates.</p>
        </div>
      )}
      <h3>Next-quarter allocation</h3>
      <form onSubmit={(event) => {
        event.preventDefault();
        void submitAllocation(new FormData(event.currentTarget));
      }}>
        <label>Additional quarterly budget ({currency}) <input name="budget" type="number" min={0} max={100000000} step={0.01} required /></label>
        <label>Constrained channel <select name="constraint_channel"><option value="">None</option>{Object.entries(channels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
        <label>Channel minimum <input name="minimum" type="number" min={0} max={100000000} step={0.01} /></label>
        <label>Channel cap <input name="cap" type="number" min={0} max={100000000} step={0.01} /></label>
        <button>Recommend split</button>
      </form>
      {allocation?.status === "insufficient_data" && <p role="status">No channel has enough mature cohort data.</p>}
      {allocation?.status === "estimated" && (
        <div aria-live="polite">
          <p>{allocation.assumption}</p>
          <table>
            <thead><tr><th scope="col">Channel</th><th scope="col">Reference spend</th><th scope="col">Proposed addition</th><th scope="col">Expected booked revenue</th></tr></thead>
            <tbody>{allocation.channels.map((row) => <tr key={row.channel}><td>{channels[row.channel]}</td><td>{money(row.baseline_quarter_spend)}</td><td>{money(row.allocation)}</td><td>{money(row.expected_won_revenue)}</td></tr>)}</tbody>
            <tfoot><tr><th scope="row">Total</th><td>—</td><td>{money(allocation.budget)}</td><td>{money(allocation.expected_won_revenue)}</td></tr></tfoot>
          </table>
          {allocation.excluded_channels.length > 0 && <p>Insufficient evidence: {allocation.excluded_channels.map((source) => channels[source]).join(", ")}.</p>}
        </div>
      )}
    </section>
  );
}
