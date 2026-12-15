import { useEffect, useRef, useState } from "react";

import { request } from "./api";

type Chart = {
  kind: "chart";
  title: string;
  chart: "bar" | "line" | "table" | "kpi";
  columns: Record<string, string>;
  rows: Record<string, string | number | null>[];
  provenance: { currency: string; date_from: string; date_to: string; model: string };
  warnings: string[];
};

type PromptResult = Chart | { kind: "clarification"; question: string } | {
  kind: "forecast";
  title: string;
  forecast: { status: string; expected_revenue: string; additional_leads: number; expected_deals: number; currency: string };
};

const exampleQuestions = [
  "Show cost per qualified lead by industry last quarter.",
  "Compare Google Ads and LinkedIn Ads by spend and won revenue this month.",
  "Show first-touch versus last-touch attribution last quarter.",
  "What if I add INR 10 lakh to LinkedIn next month?",
];

function Trend({ result }: { result: Chart }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const context = canvas.current?.getContext("2d");
    if (!context) return;
    const keys = Object.keys(result.columns);
    const values = result.rows.flatMap((row) => keys.map((key) => Number(row[key] ?? 0)));
    const max = Math.max(1, ...values);
    context.clearRect(0, 0, 640, 180);
    context.strokeStyle = "#cdd8d5";
    context.beginPath();
    context.moveTo(16, 162);
    context.lineTo(624, 162);
    context.stroke();
    keys.forEach((key, index) => {
      context.strokeStyle = index === 0 ? "#135c44" : "#6b4b97";
      context.lineWidth = 2;
      context.beginPath();
      result.rows.forEach((row, position) => {
        const x = 16 + position * 608 / Math.max(1, result.rows.length - 1);
        const y = 162 - Number(row[key] ?? 0) / max * 135;
        if (position === 0) context.moveTo(x, y);
        else context.lineTo(x, y);
      });
      context.stroke();
    });
  }, [result]);
  return <canvas ref={canvas} width={640} height={180} role="img" aria-label={`${result.title}. Exact values in the table below.`} />;
}

function ChartView({ result }: { result: Chart }) {
  const columns = Object.entries(result.columns);
  const max = Math.max(1, ...result.rows.flatMap((row) => columns.map(([key]) => Number(row[key] ?? 0))));
  return (
    <>
      <h3>{result.title}</h3>
      <p>{result.provenance.date_from} to {result.provenance.date_to} (exclusive) · {result.provenance.model.replaceAll("_", " ")} · {result.provenance.currency}</p>
      {result.chart === "line" && result.rows.length > 1 && <Trend result={result} />}
      {result.rows.length ? (
        <table>
          <thead><tr><th scope="col">Group</th>{columns.map(([key, label]) => <th key={key} scope="col">{label}</th>)}</tr></thead>
          <tbody>{result.rows.map((row, index) => (
            <tr key={index}><td>{row.label}</td>{columns.map(([key]) => (
              <td key={key}>
                {result.chart === "bar" && row[key] !== null && (
                  <meter aria-label={`${result.columns[key]} for ${row.label}`} min={0} max={max} value={Number(row[key])} />
                )} {row[key] ?? "—"}
              </td>
            ))}</tr>
          ))}</tbody>
        </table>
      ) : <p>No data matched this question.</p>}
      {result.warnings.map((warning) => <p key={warning}>{warning}</p>)}
    </>
  );
}

export function PromptWorkspace({ token }: { token: string }) {
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState<PromptResult>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit() {
    setBusy(true);
    setError("");
    setResult(undefined);
    try {
      setResult(await request<PromptResult>(token, "/prompts/dashboard", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ prompt: question }),
      }));
    } catch (error) {
      setError(error instanceof Error ? error.message : "The prompt could not be processed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-labelledby="prompts-heading">
      <h2 id="prompts-heading">Ask about revenue</h2>
      <div className="prompt-examples">
        {exampleQuestions.map((text) => <button key={text} type="button" className="link-button" onClick={() => setQuestion(text)}>{text}</button>)}
      </div>
      <form onSubmit={(event) => { event.preventDefault(); void submit(); }}>
        <label>Question <textarea required minLength={5} maxLength={1000} value={question} onChange={(event) => setQuestion(event.target.value)} rows={3} /></label>
        <button disabled={busy}>{busy ? "Generating…" : "Generate report"}</button>
      </form>
      {error && <p role="alert">{error}</p>}
      {result?.kind === "clarification" && <p role="status">{result.question}</p>}
      {result?.kind === "chart" && <ChartView result={result} />}
      {result?.kind === "forecast" && (
        <div aria-live="polite">
          <h3>{result.title}</h3>
          {result.forecast.status === "estimated" ? (
            <p>{result.forecast.additional_leads.toFixed(1)} incremental leads · {result.forecast.expected_deals.toFixed(1)} expected deals · {result.forecast.currency} {result.forecast.expected_revenue} expected booked revenue.</p>
          ) : <p>The selected channel has insufficient mature cohort data.</p>}
        </div>
      )}
    </section>
  );
}
