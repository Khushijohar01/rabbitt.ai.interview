import { useEffect, useState } from "react";

import { request } from "./api";

interface Connector {
  source: string;
  name: string;
  mode: string;
  last_import_at: string | null;
}

interface Run {
  id: string;
  source: string;
  status: "preview" | "committed";
  counts: Record<string, number>;
  errors: { row: number; sheet: string | null; message: string }[];
}

export function Imports({ token, canImport, onCommit }: {
  token: string;
  canImport: boolean;
  onCommit: () => void;
}) {
  const [connectors, setConnectors] = useState<Connector[]>([]);
  const [history, setHistory] = useState<Run[]>([]);
  const [run, setRun] = useState<Run>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [acceptValid, setAcceptValid] = useState(false);
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    request<{ items: Connector[] }>(token, "/connectors", { signal: controller.signal })
      .then(({ items }) => setConnectors(items))
      .catch((error: Error) => {
        if (!controller.signal.aborted) setError(error.message);
      });
    if (canImport) {
      request<{ items: Run[] }>(token, "/imports", { signal: controller.signal })
        .then(({ items }) => setHistory(items))
        .catch((error: Error) => {
          if (!controller.signal.aborted) setError(error.message);
        });
    }
    return () => controller.abort();
  }, [token, canImport, revision]);

  async function preview(body: FormData) {
    setBusy(true);
    setError("");
    setAcceptValid(false);
    setRun(undefined);
    try {
      setRun(await request<Run>(token, "/imports/preview", { method: "POST", body }));
      setRevision((previous) => previous + 1);
    } catch (error) {
      setError(error instanceof Error ? error.message : "Import failed.");
    } finally {
      setBusy(false);
    }
  }

  async function commit(id: string) {
    setBusy(true);
    setError("");
    try {
      setRun(await request<Run>(token, `/imports/${id}/commit`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ commit_valid_rows: acceptValid }),
      }));
      setRevision((previous) => previous + 1);
      onCommit();
    } catch (error) {
      setError(error instanceof Error ? error.message : "Commit failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-labelledby="imports-heading">
      <h2 id="imports-heading">Connections and imports</h2>
      <table>
        <thead><tr><th scope="col">Connector</th><th scope="col">Mode</th><th scope="col">Last import</th></tr></thead>
        <tbody>
          {connectors.map((connector) => (
            <tr key={connector.source}>
              <td>{connector.name}</td><td>{connector.mode}</td>
              <td>{connector.last_import_at ? new Date(connector.last_import_at).toLocaleString() : "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {error && <p role="alert">{error}</p>}
      {canImport && (
        <>
          <form onSubmit={(event) => {
            event.preventDefault();
            void preview(new FormData(event.currentTarget));
          }}>
            <label>Connector <select name="source" required>
              {connectors.map((connector) => <option key={connector.source} value={connector.source}>{connector.name}</option>)}
            </select></label>
            <label>CSV or Excel file <input type="file" name="file" accept=".csv,.xlsx" required /></label>
            <button disabled={busy || connectors.length === 0}>Preview import</button>
          </form>
          {history.length > 0 && (
            <details>
              <summary>Import history</summary>
              <ul>{history.map((record) => (
                <li key={record.id}>
                  <button type="button" onClick={() => { setRun(record); setAcceptValid(false); }}>
                    {connectors.find((item) => item.source === record.source)?.name ?? record.source} · {record.status}
                  </button>
                </li>
              ))}</ul>
            </details>
          )}
          {run && (
            <div aria-live="polite">
              <h3>{run.status === "preview" ? "Import preview" : "Import result"}</h3>
              <p>{Object.entries(run.counts).map(([label, count]) => `${count} ${label}`).join(" · ")}</p>
              {run.errors.length > 0 && (
                <details open>
                  <summary>Row errors and conflicts</summary>
                  <ol>{run.errors.map((error, index) => (
                    <li key={index}>{error.sheet ? `${error.sheet}, ` : ""}row {error.row}. {error.message}</li>
                  ))}</ol>
                </details>
              )}
              {run.status === "preview" && (
                <>
                  {run.errors.length > 0 && (
                    <label><input type="checkbox" checked={acceptValid} onChange={(event) => setAcceptValid(event.target.checked)} /> Import valid rows</label>
                  )}
                  <button disabled={busy || !run.counts.valid || (run.errors.length > 0 && !acceptValid)} onClick={() => void commit(run.id)}>
                    Commit import
                  </button>
                </>
              )}
            </div>
          )}
        </>
      )}
    </section>
  );
}
