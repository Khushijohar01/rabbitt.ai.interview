import { useEffect, useState } from "react";

import { request } from "./api";

interface Version {
  id: string;
  model_type: "scoring" | "planner";
  status: "ACTIVE" | "CANDIDATE" | "RETIRED";
  created_at: string;
  metrics: { eligible?: boolean; candidate_average_precision?: number; samples?: number };
}

export function Learning({ token, onChange }: { token: string; onChange: () => void }) {
  const [versions, setVersions] = useState<Version[]>([]);
  const [evaluation, setEvaluation] = useState<{ scoring: { samples: number; eligible: boolean }; planner: { eligible: boolean } }>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    request<{ items: Version[] }>(token, "/learning/versions", { signal: controller.signal })
      .then((result) => setVersions(result.items))
      .catch((error: Error) => {
        if (!controller.signal.aborted) setError(error.message);
      });
    return () => controller.abort();
  }, [token]);

  async function submit(path: string, body?: object) {
    setBusy(true);
    setError("");
    try {
      const result = await request<{ evaluation?: typeof evaluation }>(token, path, {
        method: "POST",
        ...(body ? { headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {}),
      });
      if (result.evaluation) setEvaluation(result.evaluation);
      const items = await request<{ items: Version[] }>(token, "/learning/versions");
      setVersions(items.items);
      onChange();
    } catch (error) {
      setError(error instanceof Error ? error.message : "Learning request failed.");
    } finally {
      setBusy(false);
    }
  }

  async function download() {
    setError("");
    const response = await fetch("/api/v1/learning/skill", { headers: { Authorization: `Bearer ${token}` } });
    if (!response.ok) {
      setError("Run an evaluation before downloading the skill.");
      return;
    }
    const url = URL.createObjectURL(await response.blob());
    const link = document.createElement("a");
    link.href = url;
    link.download = "skill.md";
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  return (
    <section aria-labelledby="learning-heading">
      <h2 id="learning-heading">Outcome learning</h2>
      <form onSubmit={(event) => {
        event.preventDefault();
        const cutoff = new FormData(event.currentTarget).get("as_of");
        void submit("/learning/runs", { as_of: cutoff || null });
      }}>
        <label>Observation cutoff <input name="as_of" type="date" /></label>
        <button disabled={busy}>Evaluate candidates</button>
        <button disabled={busy} type="button" onClick={() => void download().catch(() => setError("Skill download failed."))}>Download generated skill</button>
      </form>
      {error && <p role="alert">{error}</p>}
      {evaluation && <p role="status">{evaluation.scoring.samples} scored outcomes evaluated. Scoring candidate {evaluation.scoring.eligible ? "passed" : "did not pass"}. Planner candidate {evaluation.planner.eligible ? "passed" : "did not pass"}.</p>}
      {versions.length > 0 && (
        <table>
          <thead><tr><th scope="col">Version</th><th scope="col">Type</th><th scope="col">Status</th><th scope="col">Evaluation</th><th scope="col">Action</th></tr></thead>
          <tbody>{versions.map((version) => (
            <tr key={version.id}>
              <td><code>{version.id}</code></td><td>{version.model_type}</td><td>{version.status.toLowerCase()}</td>
              <td>{version.metrics.eligible === undefined ? "Baseline" : version.metrics.eligible ? "Passed" : "Did not pass"}</td>
              <td>
                {version.status === "CANDIDATE" && version.metrics.eligible &&
                  <button disabled={busy} onClick={() => void submit(`/learning/versions/${version.id}/promote`)}>Promote {version.model_type}</button>}
                {version.status === "RETIRED" &&
                  <button disabled={busy} onClick={() => void submit(`/learning/versions/${version.id}/rollback`)}>Restore {version.model_type}</button>}
              </td>
            </tr>
          ))}</tbody>
        </table>
      )}
    </section>
  );
}
