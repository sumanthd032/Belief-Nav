import { useEffect, useState } from "react";
import { api, ApiError } from "../api/client";
import type {
  BuildingSummary,
  DraftChecks,
  DraftDiff,
  DraftInfo,
  Me,
} from "../api/types";

const PRODUCT_NAMES: Record<string, string> = {
  nav_graph: "Navigation graph",
  scene_graph: "Places",
  text_anchors: "Text anchors",
};

/** One line per product part with something changed, e.g. "Navigation
 * graph edges: 2 added, 1 changed". Empty when the draft changes nothing. */
export function diffLines(diff: DraftDiff): string[] {
  const out: string[] = [];
  for (const [product, parts] of Object.entries(diff))
    for (const [part, d] of Object.entries(parts)) {
      const bits = (["added", "removed", "changed"] as const)
        .filter((k) => d[k].length)
        .map((k) => `${d[k].length} ${k}`);
      if (bits.length)
        out.push(
          `${PRODUCT_NAMES[product] ?? product}${part === "places" ? "" : ` ${part}`}: ${bits.join(", ")}`,
        );
    }
  return out;
}

/** Problems a publisher should look at before publishing: floors whose
 * graph falls apart into pieces, and no stairs between floors. */
export function checkProblems(c: DraftChecks): string[] {
  const out: string[] = [];
  for (const [f, x] of Object.entries(c.floors))
    if (x.pieces.length > 1)
      out.push(
        `Floor ${f}: the graph is in ${x.pieces.length} pieces (${x.pieces.join(", ")} nodes)`,
      );
  if (Object.keys(c.floors).length > 1 && c.stairs_edges === 0)
    out.push("No stairs join the floors");
  return out;
}

const message = (e: unknown) => (e instanceof ApiError ? e.message : String(e));

/** The publish view (S8.7): what the draft changes, the checks, publish,
 * and the published versions with roll back. */
export function Publish({
  me,
  building,
  draft,
  dirty,
  onChanged,
}: {
  me: Me;
  building: BuildingSummary;
  draft?: DraftInfo;
  dirty: boolean;
  onChanged: () => Promise<void>;
}) {
  const [diff, setDiff] = useState<DraftDiff | null>(null);
  const [checks, setChecks] = useState<DraftChecks | null>(null);
  const [sure, setSure] = useState(false);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const canPublish = me.can.includes("publish");
  const open = draft?.status === "open";

  useEffect(() => {
    if (!draft) return;
    let off = false;
    Promise.all([api.diff(draft.id), api.qa(draft.id)])
      .then(([d, c]) => {
        if (off) return;
        setDiff(d);
        setChecks(c);
      })
      .catch((e: unknown) => setError(message(e)));
    return () => {
      off = true;
    };
  }, [draft]);

  async function publish() {
    if (!draft) return;
    setBusy(true);
    setError("");
    try {
      const d = await api.publish(draft.id);
      setNote(`Published ${d.published_version}. The app downloads it next.`);
      setSure(false);
      await onChanged();
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }

  async function makeCurrent(version: string) {
    if (!window.confirm(`Serve ${version} to the app again?`)) return;
    setError("");
    try {
      await api.setCurrent(building.building_id, version);
      setNote(`The app now gets ${version}.`);
      await onChanged();
    } catch (e) {
      setError(message(e));
    }
  }

  const lines = diff ? diffLines(diff) : [];
  const problems = checks ? checkProblems(checks) : [];
  const versions = [...building.versions].reverse();

  return (
    <div style={{ padding: 16, overflow: "auto", height: "100%" }}>
      <h2>Publish</h2>
      {!draft ? (
        <p className="muted">Choose a draft to see what it changes.</p>
      ) : (
        <section aria-label="Draft changes">
          <p>
            Draft {draft.id} from {draft.base_version}, {draft.edits} edits by{" "}
            {draft.created_by}.
          </p>
          {diff &&
            (lines.length ? (
              <ul>
                {lines.map((l) => (
                  <li key={l}>{l}</li>
                ))}
              </ul>
            ) : (
              <p className="muted">This draft changes nothing yet.</p>
            ))}
          {diff && (
            <details>
              <summary>Every changed item</summary>
              <pre style={{ whiteSpace: "pre-wrap" }}>
                {JSON.stringify(diff, null, 1)}
              </pre>
            </details>
          )}
          <h3>Checks</h3>
          {checks &&
            (problems.length ? (
              <ul>
                {problems.map((p) => (
                  <li key={p} className="error">
                    {p}
                  </li>
                ))}
              </ul>
            ) : (
              <p>The graph of every floor is in one piece.</p>
            ))}
          {open && canPublish && (
            <>
              {dirty && (
                <p className="error" role="alert">
                  The map has unsaved edits. Save them to the draft first.
                </p>
              )}
              <div className="row">
                <label>
                  <input
                    type="checkbox"
                    checked={sure}
                    onChange={(e) => setSure(e.target.checked)}
                  />{" "}
                  I checked the changes
                  {problems.length ? " and the problems above" : ""}
                </label>
              </div>
              <button
                className="primary"
                disabled={!sure || busy || dirty || !lines.length}
                onClick={publish}
              >
                Publish a new version
              </button>
            </>
          )}
          {open && !canPublish && (
            <p className="muted">An admin publishes this draft.</p>
          )}
        </section>
      )}
      <p aria-live="polite">{note}</p>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <h3>Published versions</h3>
      <table>
        <thead>
          <tr>
            <th>Version</th>
            <th>Made</th>
            <th>By</th>
            <th>Bundle</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {versions.map((v) => (
            <tr key={v.map_version}>
              <td>
                {v.map_version}
                {v.current && <strong> (served)</strong>}
              </td>
              <td>{new Date(v.created_at).toLocaleString()}</td>
              <td>{v.published_by ?? "mapping run"}</td>
              <td title={v.bundle_sha256}>
                {(v.bundle_bytes / 1024).toFixed(0)} KB, sha256{" "}
                <code>{v.bundle_sha256.slice(0, 12)}</code>
              </td>
              <td>
                {canPublish && !v.current && (
                  <button onClick={() => makeCurrent(v.map_version)}>
                    {v.created_at <
                    (versions.find((x) => x.current)?.created_at ?? "")
                      ? "Roll back to this"
                      : "Serve this"}
                  </button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
