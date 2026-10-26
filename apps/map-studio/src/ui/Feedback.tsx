import { useEffect, useState } from "react";
import { api, ApiError } from "../api/client";
import type {
  BuildingChange,
  BuildingSummary,
  FeedbackReport,
} from "../api/types";

export const CHANGE_NAMES: Record<BuildingChange, string> = {
  PLACE_MOVED_OR_CLOSED: "A place moved or closed",
  PATH_BLOCKED: "A path or door was blocked",
  NAME_OR_SIGN_WRONG: "A name or sign was wrong",
};

/** "A place moved or closed: 2; ...; No, all as shown: 5", or "No answers". */
export function changeLine(r: FeedbackReport): string {
  const parts = (Object.keys(CHANGE_NAMES) as BuildingChange[])
    .filter((k) => r.survey.changes[k])
    .map((k) => `${CHANGE_NAMES[k]}: ${r.survey.changes[k]}`);
  if (r.survey.unchanged) parts.push(`No, all as shown: ${r.survey.unchanged}`);
  return parts.length ? parts.join("; ") : "No answers";
}

/** "4.5 from 2 answers (1: 0, 2: 0, 3: 0, 4: 1, 5: 1)", or "No answers". */
export function ratingLine(mean: number | null | undefined, counts: number[]) {
  const n = counts.reduce((a, b) => a + b, 0);
  if (!n || mean == null) return "No answers";
  const per = counts.map((c, i) => `${i + 1}: ${c}`).join(", ");
  return `${mean.toFixed(1)} from ${n} answer${n === 1 ? "" : "s"} (${per})`;
}

/** What to do about the flags, one line each: places to edit, areas to re-scan. */
export function flagLines(r: FeedbackReport): string[] {
  const floor = (f?: number | null) => (f == null ? "" : `, floor ${f}`);
  return [
    ...r.places
      .filter((p) => p.flagged)
      .map(
        (p) =>
          `Check ${p.name}${floor(p.floor)}: ${p.does_not_work} of ${p.works + p.does_not_work} visitors said it does not work`,
      ),
    ...r.areas
      .filter((a) => a.flagged)
      .map(
        (a) =>
          `Re-scan ${a.name}${floor(a.floor)}: ${a.failures} of ${a.queries} position fixes failed`,
      ),
  ];
}

const message = (e: unknown) => (e instanceof ApiError ? e.message : String(e));

/** The feedback view (S14.8, D-0221): change flags from arrival answers and
 * failed position fixes, the ratings and the suggestions of one map version. */
export function Feedback({ building }: { building: BuildingSummary }) {
  const [version, setVersion] = useState<string>("");
  const [report, setReport] = useState<FeedbackReport | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let off = false;
    api
      .feedback(building.building_id, version || undefined)
      .then((r) => {
        if (off) return;
        setReport(r);
        setError("");
      })
      .catch((e: unknown) => setError(message(e)));
    return () => {
      off = true;
    };
  }, [building.building_id, version]);

  const versions = report
    ? [...new Set([report.map_version, ...report.versions])]
    : [];
  const lines = report ? flagLines(report) : [];

  return (
    <div style={{ padding: 16, overflow: "auto", height: "100%" }}>
      <h2>Feedback</h2>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {report && (
        <>
          <div className="row">
            <label>
              Map version{" "}
              <select
                value={report.map_version}
                onChange={(e) => setVersion(e.target.value)}
              >
                {versions.map((v) => (
                  <option key={v} value={v}>
                    {v}
                    {v === building.current ? " (served)" : ""}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <p className="muted">
            Since {report.since}; records are deleted after{" "}
            {report.retention_days} days. A new map version starts with no
            flags.
          </p>
          <h3>Change flags</h3>
          {lines.length ? (
            <ul>
              {lines.map((l) => (
                <li key={l} className="error">
                  {l}
                </li>
              ))}
            </ul>
          ) : (
            <p>Nothing is flagged.</p>
          )}
          <h3>Arrival answers by place</h3>
          {report.places.length ? (
            <table>
              <thead>
                <tr>
                  <th>Place</th>
                  <th>Floor</th>
                  <th>Works</th>
                  <th>Does not work</th>
                  <th>Last answer</th>
                </tr>
              </thead>
              <tbody>
                {report.places.map((p) => (
                  <tr key={p.place}>
                    <td title={p.place}>
                      {p.name}
                      {p.flagged && <strong> (flagged)</strong>}
                    </td>
                    <td>{p.floor ?? ""}</td>
                    <td>{p.works}</td>
                    <td>{p.does_not_work}</td>
                    <td>{p.last_day}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <p className="muted">No arrival answers yet.</p>
          )}
          <h3>Position fixes by area</h3>
          {report.areas.length ? (
            <table>
              <thead>
                <tr>
                  <th>Area</th>
                  <th>Floor</th>
                  <th>Queries</th>
                  <th>Failed</th>
                </tr>
              </thead>
              <tbody>
                {report.areas.map((a) => (
                  <tr key={a.area}>
                    <td title={a.area}>
                      {a.name}
                      {a.flagged && <strong> (flagged)</strong>}
                    </td>
                    <td>{a.floor ?? ""}</td>
                    <td>{a.queries}</td>
                    <td>
                      {a.failures} ({Math.round((100 * a.failures) / a.queries)}
                      %)
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <p className="muted">No position fixes counted yet.</p>
          )}
          <h3>Visitor answers</h3>
          <p>
            Finding the way:{" "}
            {ratingLine(
              report.survey.ease_rating_mean,
              report.survey.ease_ratings,
            )}
          </p>
          <p>
            Directions:{" "}
            {ratingLine(
              report.survey.directions_rating_mean,
              report.survey.directions_ratings,
            )}
          </p>
          <p>Different from the app: {changeLine(report)}</p>
          <h3>Reported changes and suggestions</h3>
          {report.reports.length ? (
            <ul>
              {report.reports.map((s, i) => (
                <li key={`${s.day}-${i}`}>
                  <span className="muted">
                    {s.day}
                    {s.place_name ? `, ${s.place_name}` : ""}:
                  </span>{" "}
                  {[...s.changes.map((c) => CHANGE_NAMES[c]), s.suggestion]
                    .filter(Boolean)
                    .join(". ")}
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted">No reported changes or suggestions yet.</p>
          )}
        </>
      )}
    </div>
  );
}
