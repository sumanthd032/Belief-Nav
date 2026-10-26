import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ComponentType,
  type ReactNode,
} from "react";
import { api, ApiError } from "../api/client";
import type { BuildingSummary, DraftInfo, Me } from "../api/types";
import { useKeys, type KeyAction } from "./keys";
import { Feedback } from "./Feedback";
import { Publish } from "./Publish";

export interface Layers {
  graph: boolean;
  anchors: boolean;
  places: boolean;
  proposals: boolean;
  cloud: boolean;
}

export interface WorkspaceProps {
  me: Me;
  building: BuildingSummary;
  draft: DraftInfo;
  floor: number;
  layers: Layers;
  onAction: (register: (a: KeyAction) => void) => void;
  setInspector: (node: ReactNode) => void;
  setQueue: (n: number) => void;
  refreshDraft: () => Promise<void>;
  setFloor: (f: number) => void;
  setDirty: (dirty: boolean) => void;
}

/** The layout of UX.md section 13: floors, layers and the review queue on
 * the left, the view in the centre, the inspector on the right. */
export function Shell({
  me,
  onSignOut,
  workspace: Workspace,
}: {
  me: Me;
  onSignOut: () => void;
  workspace?: ComponentType<WorkspaceProps>;
}) {
  const [buildings, setBuildings] = useState<BuildingSummary[]>([]);
  const [buildingId, setBuildingId] = useState<string>("");
  const [drafts, setDrafts] = useState<DraftInfo[]>([]);
  const [draftId, setDraftId] = useState<string>("");
  const [chosenFloor, setFloor] = useState<number | null>(null);
  const [layers, setLayers] = useState<Layers>({
    graph: true,
    anchors: true,
    places: true,
    proposals: false,
    cloud: false,
  });
  const [inspector, setInspector] = useState<ReactNode>(null);
  const [queue, setQueue] = useState(0);
  const [error, setError] = useState("");
  const [view, setView] = useState<"map" | "publish" | "feedback">("map");
  const [dirty, setDirty] = useState(false);
  const childAction = useRef<((a: KeyAction) => void) | null>(null);
  const registerAction = useCallback((register: (a: KeyAction) => void) => {
    childAction.current = register;
  }, []);

  const building = buildings.find((b) => b.building_id === buildingId);
  const draft = drafts.find((d) => d.id === draftId);
  const floors = useMemo(
    () => building?.versions.find((v) => v.current)?.floors ?? [],
    [building],
  );
  const floor =
    chosenFloor !== null && floors.includes(chosenFloor)
      ? chosenFloor
      : (floors[0] ?? 0);

  const loadBuildings = useCallback(
    () =>
      api.buildings().then((bs) => {
        setBuildings(bs);
        setBuildingId((cur) =>
          bs.some((b) => b.building_id === cur)
            ? cur
            : (bs[0]?.building_id ?? ""),
        );
      }),
    [],
  );

  useEffect(() => {
    loadBuildings().catch((e: ApiError) => setError(e.message));
  }, [loadBuildings]);

  const loadDrafts = useCallback(
    () =>
      buildingId
        ? api.drafts(buildingId).then((ds) => {
            setDrafts(ds);
            setDraftId((cur) => {
              if (ds.some((d) => d.id === cur)) return cur;
              const open = ds.filter((d) => d.status === "open");
              return open.length ? open[open.length - 1].id : "";
            });
          })
        : Promise.resolve(),
    [buildingId],
  );

  useEffect(() => {
    loadDrafts().catch((e: ApiError) => setError(e.message));
  }, [loadDrafts]);

  useKeys((a: KeyAction) => {
    if (a.startsWith("floor")) {
      const i = Number(a.slice(5)) - 1;
      if (floors[i] !== undefined) setFloor(floors[i]);
    } else if (a === "toggleGraph") {
      setLayers((l) => ({ ...l, graph: !l.graph }));
    } else {
      childAction.current?.(a);
    }
  });

  async function startDraft() {
    setError("");
    try {
      const d = await api.newDraft(buildingId);
      await loadDrafts();
      setDraftId(d.id);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
    }
  }

  const status = draft
    ? draft.status === "open"
      ? `Draft from ${building?.current ?? ""}`
      : `Draft ${draft.status}`
    : building?.current
      ? `Published ${building.current}`
      : "No map yet";

  return (
    <div className="app">
      <header className="header">
        <img src="./logo-lockup.svg" alt="BeliefNav" />
        <strong>Map Studio</strong>
        <label>
          Building{" "}
          <select
            value={buildingId}
            onChange={(e) => setBuildingId(e.target.value)}
          >
            {buildings.map((b) => (
              <option key={b.building_id} value={b.building_id}>
                {b.building_id}
              </option>
            ))}
          </select>
        </label>
        <span className="badge" aria-live="polite">
          {status}
        </span>
        <div className="row" role="tablist" aria-label="View">
          {(
            [
              ["map", "Map"],
              ["publish", "Publish"],
              ...(me.can.includes("read_feedback")
                ? ([["feedback", "Feedback"]] as const)
                : []),
            ] as const
          ).map(([v, label]) => (
            <button
              key={v}
              role="tab"
              aria-selected={view === v}
              aria-pressed={view === v}
              onClick={() => setView(v)}
              disabled={!building}
            >
              {label}
            </button>
          ))}
        </div>
        <span className="spacer" />
        <span className="muted">
          {me.user} ({me.role})
        </span>
        <button onClick={onSignOut}>Sign out</button>
      </header>
      <div className="panes">
        <nav className="pane" aria-label="Floors, layers and review queue">
          <h2>Floors</h2>
          <div className="row">
            {floors.map((f, i) => (
              <button
                key={f}
                aria-pressed={f === floor}
                title={`Key ${i + 1}`}
                onClick={() => setFloor(f)}
              >
                {f}
              </button>
            ))}
          </div>
          <h2>Layers</h2>
          {(
            [
              ["graph", "Navigation graph (G)"],
              ["anchors", "Text anchors"],
              ["places", "Rooms and places"],
              ["proposals", "All proposals to review"],
              ["cloud", "3D point cloud"],
            ] as const
          ).map(([k, label]) => (
            <div className="row" key={k}>
              <label>
                <input
                  type="checkbox"
                  checked={layers[k]}
                  onChange={(e) =>
                    setLayers((l) => ({ ...l, [k]: e.target.checked }))
                  }
                />{" "}
                {label}
              </label>
            </div>
          ))}
          <h2>Drafts</h2>
          <div className="list">
            {drafts.map((d) => (
              <button
                key={d.id}
                aria-pressed={d.id === draftId}
                onClick={() => setDraftId(d.id)}
              >
                {d.id} {d.status} by {d.created_by}
              </button>
            ))}
          </div>
          {me.can.includes("create_draft") && (
            <button onClick={startDraft} disabled={!building?.current}>
              Start a draft
            </button>
          )}
          <h2>Review queue</h2>
          <p>{queue} proposals to check</p>
          {queue > 0 && view === "map" && draft && (
            <button
              className="primary"
              onClick={() => childAction.current?.("next")}
            >
              Review next proposal (N)
            </button>
          )}
          <p className="muted">
            Keys: <kbd>A</kbd> accept, <kbd>R</kbd> reject, <kbd>E</kbd> edit,{" "}
            <kbd>N</kbd> next, <kbd>G</kbd> graph, <kbd>1</kbd> to <kbd>9</kbd>{" "}
            floors
          </p>
          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
        </nav>
        <main className="centre" aria-label="Map view">
          {view === "publish" && building && (
            <Publish
              me={me}
              building={building}
              draft={draft}
              dirty={dirty}
              onChanged={async () => {
                await Promise.all([loadBuildings(), loadDrafts()]);
              }}
            />
          )}
          {view === "feedback" && building && <Feedback building={building} />}
          {building && draft && Workspace ? (
            <div
              hidden={view !== "map"}
              style={{ position: "absolute", inset: 0 }}
            >
              <Workspace
                key={draft.id}
                me={me}
                building={building}
                draft={draft}
                floor={floor}
                layers={layers}
                onAction={registerAction}
                setInspector={setInspector}
                setQueue={setQueue}
                refreshDraft={loadDrafts}
                setFloor={setFloor}
                setDirty={setDirty}
              />
            </div>
          ) : (
            view === "map" && (
              <p className="muted" style={{ padding: 16 }}>
                {building
                  ? "Choose or start a draft to review the map."
                  : "Loading buildings"}
              </p>
            )
          )}
        </main>
        <aside className="pane" aria-label="Inspector">
          <h2>Inspector</h2>
          {inspector ?? <p className="muted">Select something on the map.</p>}
        </aside>
      </div>
    </div>
  );
}
