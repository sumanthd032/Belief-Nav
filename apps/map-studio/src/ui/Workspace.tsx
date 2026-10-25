import {
  lazy,
  Suspense,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { api, ApiError } from "../api/client";
import type {
  EdgeKind,
  FloorRaster,
  NavGraph,
  NavNodeKind,
  Proposal,
  SceneGraph,
  TextAnchorSet,
} from "../api/types";
import * as edit from "../edit/graph";
import * as places from "../edit/places";
import { FloorView, type Selection } from "../views/FloorView";
import { once } from "./inflight";
import type { KeyAction } from "./keys";
import { PlacePanel, ProposalPanel, RoomAdder } from "./Panels";
import type { WorkspaceProps } from "./Shell";

const CloudView = lazy(() =>
  import("../views/CloudView").then((m) => ({ default: m.CloudView })),
);

interface Saved {
  nav: NavGraph;
  scene: SceneGraph;
  anchors: TextAnchorSet;
  proposals: Proposal[];
}

interface Work {
  nav: NavGraph;
  scene: SceneGraph;
}

type Mode = "select" | "add" | "connect";
const NODE_KINDS: NavNodeKind[] = [
  "CORRIDOR",
  "JUNCTION",
  "DOOR",
  "POI",
  "STAIRS",
  "LIFT",
  "ENTRANCE",
];
const EDGE_KINDS: EdgeKind[] = ["WALK", "STAIRS", "LIFT", "RAMP"];
const NEARBY_M = 5;

const message = (e: unknown) => (e instanceof ApiError ? e.message : String(e));

/** The centre of Map Studio: one draft on the chosen floor, with the
 * graph editor (S8.4) and the places review (S8.5). Graph and place edits
 * stay local until Save writes them to the draft, where the server checks
 * them against the contracts; proposal decisions are written at once. */
export function Workspace(p: WorkspaceProps) {
  const {
    draft,
    floor,
    layers,
    setInspector,
    me,
    onAction,
    setQueue,
    setFloor,
  } = p;
  const open = draft.status === "open";
  const canGraph = open && me.can.includes("edit_graph");
  const canPlaces = open && me.can.includes("edit_places");
  const [saved, setSaved] = useState<Saved | null>(null);
  const [work, setWork] = useState<Work | null>(null);
  const [history, setHistory] = useState<Work[]>([]);
  const [raster, setRaster] = useState<{
    url: string;
    raster: FloorRaster;
  } | null>(null);
  const [selection, setSelection] = useState<Selection>(null);
  const [mode, setMode] = useState<Mode>("select");
  const [from, setFrom] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const [loads, setLoads] = useState(0);

  useEffect(() => {
    let off = false;
    Promise.all([
      api.navGraph(draft.id),
      api.sceneGraph(draft.id),
      api.textAnchors(draft.id),
      api.proposals(draft.id),
    ])
      .then(([nav, scene, anchors, proposals]) => {
        if (off) return;
        setSaved({ nav, scene, anchors, proposals });
        setWork({ nav, scene });
        setHistory([]);
      })
      .catch((e: unknown) => setError(message(e)));
    return () => {
      off = true;
    };
  }, [draft.id, loads]);

  useEffect(() => {
    let off = false;
    let url = "";
    api
      .floorRaster(draft.id, floor)
      .then((r) => {
        url = r.url;
        if (!off) setRaster(r);
      })
      .catch((e: unknown) => setError(message(e)));
    return () => {
      off = true;
      if (url) URL.revokeObjectURL(url);
    };
  }, [draft.id, floor]);

  const dirtyNav = !!saved && !!work && work.nav !== saved.nav;
  const dirtyScene = !!saved && !!work && work.scene !== saved.scene;
  const { setDirty } = p;
  useEffect(
    () => setDirty(dirtyNav || dirtyScene),
    [setDirty, dirtyNav, dirtyScene],
  );

  const change = useCallback(
    (next: Partial<Work>) => {
      if (!work) return;
      setHistory((h) => [...h.slice(-49), work]);
      setWork({ ...work, ...next });
      setNote("");
    },
    [work],
  );

  const undo = useCallback(() => {
    if (!history.length) return;
    setWork(history[history.length - 1]);
    setHistory(history.slice(0, -1));
  }, [history]);

  const queue = useMemo(
    () =>
      (saved?.proposals ?? [])
        .filter((q) => q.status === "proposed")
        .sort((a, b) => a.floor - b.floor || b.score_max - a.score_max),
    [saved],
  );
  useEffect(() => setQueue(queue.length), [queue, setQueue]);

  // A floor change drops a selection that belongs to another floor.
  const [shownFloor, setShownFloor] = useState(floor);
  if (shownFloor !== floor) {
    setShownFloor(floor);
    const on =
      selection?.kind === "node"
        ? work?.nav.nodes.find((n) => n.id === selection.id)?.floor
        : selection?.kind === "place"
          ? work?.scene.nodes.find((n) => n.id === selection.id)?.floor
          : selection?.kind === "proposal"
            ? saved?.proposals.find((q) => q.id === selection.id)?.floor
            : selection?.kind === "anchor"
              ? saved?.anchors.anchors.find((a) => a.id === selection.id)?.floor
              : undefined;
    if (selection && on !== floor) setSelection(null);
  }

  // One proposal decision at a time: key presses arrive faster than the
  // server answers.
  const deciding = useRef(false);
  const decide = useCallback(
    async (
      q: Proposal,
      decision: "accept" | "reject" | "merge",
      name?: string,
      target?: string,
      affordances?: string[],
    ) => {
      if (!saved || !work) return;
      if (dirtyScene) {
        setNote("Save your place edits before deciding on proposals");
        return;
      }
      try {
        const ran = await once(deciding, async () => {
          await api.decide(draft.id, q.id, decision, name, target, affordances);
          const [scene, proposals] = await Promise.all([
            api.sceneGraph(draft.id),
            api.proposals(draft.id),
          ]);
          setSaved({ ...saved, scene, proposals });
          setWork({ ...work, scene });
          const i = queue.findIndex((x) => x.id === q.id);
          const next = queue[i + 1];
          if (next) {
            setFloor(next.floor);
            setSelection({ kind: "proposal", id: next.id });
          }
          setNote(
            `${q.label}: ${decision === "accept" ? "accepted" : decision === "merge" ? "merged" : "rejected"}`,
          );
        });
        if (!ran) setNote("Still saving the last decision");
      } catch (e) {
        setError(message(e));
      }
    },
    [saved, work, dirtyScene, draft.id, queue, setFloor],
  );

  const removeSelected = useCallback(() => {
    if (!work || !selection) return;
    if (selection.kind === "edge" && canGraph) {
      change({ nav: edit.deleteEdge(work.nav, selection.id) });
      setSelection(null);
    } else if (selection.kind === "node" && canGraph) {
      const on = edit.placesOn(work.scene, selection.id);
      if (on.length) {
        setNote(
          `Move or remove the places on this node first: ${on.join(", ")}`,
        );
        return;
      }
      change({ nav: edit.deleteNode(work.nav, selection.id) });
      setSelection(null);
    }
  }, [work, selection, canGraph, change]);

  useEffect(() => {
    onAction((a: KeyAction) => {
      const current =
        selection?.kind === "proposal"
          ? saved?.proposals.find((q) => q.id === selection.id)
          : undefined;
      if (a === "delete") removeSelected();
      else if (a === "undo") undo();
      else if (a === "next" && queue.length) {
        const i = current ? queue.findIndex((q) => q.id === current.id) : -1;
        const next = queue[(i + 1) % queue.length];
        setFloor(next.floor);
        setSelection({ kind: "proposal", id: next.id });
      } else if (current && current.status === "proposed" && canPlaces) {
        if (a === "accept") {
          const name = (
            document.getElementById("proposal-name") as HTMLInputElement | null
          )?.value;
          void decide(current, "accept", name);
        } else if (a === "reject") void decide(current, "reject");
        else if (a === "edit")
          document.getElementById("proposal-name")?.focus();
      }
    });
  }, [
    onAction,
    removeSelected,
    undo,
    queue,
    selection,
    saved,
    decide,
    canPlaces,
    setFloor,
  ]);

  async function save() {
    if (!saved || !work) return;
    setError("");
    try {
      if (dirtyNav) await api.putNavGraph(draft.id, work.nav);
      if (dirtyScene) await api.putSceneGraph(draft.id, work.scene);
      setSaved({ ...saved, nav: work.nav, scene: work.scene });
      setHistory([]);
      setNote("Saved to the draft");
      await p.refreshDraft();
    } catch (e) {
      setError(message(e));
    }
  }

  async function importTimetable(file: File) {
    setError("");
    try {
      const r = await api.importTimetables(draft.id, await file.text());
      setLoads((n) => n + 1);
      setNote(
        `Timetable: ${r.slots} slots for ${r.rooms} rooms` +
          (r.unmatched.length
            ? `; no room named ${r.unmatched.join(", ")}`
            : ""),
      );
    } catch (e) {
      setError(message(e));
    }
  }

  const onFloor = useMemo(() => {
    if (!saved || !work) return null;
    const nodes = work.nav.nodes.filter((n) => n.floor === floor);
    const ids = new Set(nodes.map((n) => n.id));
    return {
      nodes,
      edges: work.nav.edges.filter((e) => ids.has(e.u) && ids.has(e.v)),
      anchors: saved.anchors.anchors.filter((a) => a.floor === floor),
      places: work.scene.nodes.filter(
        (s) => s.floor === floor && s.kind !== "FLOOR",
      ),
      proposals: saved.proposals.filter((q) => q.floor === floor),
    };
  }, [saved, work, floor]);

  const floorY = useMemo(() => {
    const ys = (onFloor?.nodes ?? [])
      .map((n) => n.xyz[1])
      .sort((a, b) => a - b);
    return ys.length
      ? ys[Math.floor(ys.length / 2)]
      : (raster?.raster.floor_y_m ?? 0);
  }, [onFloor, raster]);

  function select(s: Selection) {
    if (mode === "connect" && canGraph && work && s?.kind === "node") {
      if (!from) {
        setFrom(s.id);
        setNote("Now click the node to connect to");
      } else {
        change({ nav: edit.connect(work.nav, from, s.id) });
        setFrom(null);
        setNote("Connected");
      }
    }
    setSelection(s);
  }

  useEffect(() => {
    if (!saved || !work || !selection) {
      setInspector(null);
      return;
    }
    const nav = work.nav;
    const scene = work.scene;
    if (selection.kind === "node") {
      const n = nav.nodes.find((x) => x.id === selection.id);
      if (!n) return setInspector(null);
      setInspector(
        <div>
          <NodeDetails
            node={n}
            edges={nav.edges.filter((e) => e.u === n.id || e.v === n.id).length}
            placesHere={scene.nodes.filter((s) => s.nav_node === n.id)}
            onSelectPlace={(id) => setSelection({ kind: "place", id })}
            canEdit={canGraph}
            onKind={(k) => change({ nav: edit.setNodeKind(nav, n.id, k) })}
            onDelete={removeSelected}
          />
          {canGraph && (
            <RoomAdder
              node={n}
              onAdd={(label, aliases) => {
                const added = places.addRoom(scene, n, label, aliases, me.user);
                change({ scene: added.graph });
                setSelection({ kind: "place", id: added.id });
              }}
            />
          )}
        </div>,
      );
    } else if (selection.kind === "edge") {
      const e = nav.edges.find((x) => x.id === selection.id);
      if (!e) return setInspector(null);
      setInspector(
        <EdgeDetails
          edge={e}
          canEdit={canGraph}
          onEdge={(patch) => change({ nav: edit.setEdge(nav, e.id, patch) })}
          onReverse={() => change({ nav: edit.reverseEdge(nav, e.id) })}
          onDelete={removeSelected}
        />,
      );
    } else if (selection.kind === "place") {
      const s = scene.nodes.find((x) => x.id === selection.id);
      if (!s) return setInspector(null);
      setInspector(
        <PlacePanel
          key={s.id}
          place={s}
          canEdit={canPlaces}
          canRemove={canGraph}
          onSave={(label, aliases) =>
            change({ scene: places.rename(scene, s.id, label, aliases) })
          }
          onAffordances={(a) =>
            change({ scene: places.setAffordances(scene, s.id, a) })
          }
          onKnowledge={(k) =>
            change({ scene: places.setKnowledge(scene, s.id, k) })
          }
          onRemove={() => {
            change({ scene: places.removePlace(scene, s.id) });
            setSelection(null);
          }}
          onSelectNode={() => {
            setFloor(s.floor);
            setSelection({ kind: "node", id: s.nav_node });
          }}
        />,
      );
    } else if (selection.kind === "anchor") {
      const a = saved.anchors.anchors.find((x) => x.id === selection.id);
      if (!a) return setInspector(null);
      setInspector(
        <dl>
          <dt>Text read</dt>
          <dd>{a.text_raw}</dd>
          <dt>Kind</dt>
          <dd>{a.kind.toLowerCase().replace("_", " ")}</dd>
          <dt>Seen in</dt>
          <dd>
            {a.n_obs} views, legible to {a.legibility_m.toFixed(1)} m
          </dd>
        </dl>,
      );
    } else {
      const q = saved.proposals.find((x) => x.id === selection.id);
      if (!q) return setInspector(null);
      const nearby = scene.nodes.filter(
        (s) =>
          s.floor === q.floor &&
          s.kind !== "FLOOR" &&
          Math.hypot(s.xyz[0] - q.xyz[0], s.xyz[2] - q.xyz[2]) <= NEARBY_M,
      );
      setInspector(
        <ProposalPanel
          key={q.id}
          proposal={q}
          draftId={draft.id}
          canDecide={canPlaces}
          nearby={nearby}
          onDecide={(d, name, target, affordances) =>
            void decide(q, d, name, target, affordances)
          }
        />,
      );
    }
  }, [
    saved,
    work,
    selection,
    draft.id,
    canGraph,
    canPlaces,
    change,
    removeSelected,
    decide,
    me.user,
    setInspector,
    setFloor,
  ]);

  if (error && !onFloor)
    return (
      <p className="error" style={{ padding: 16 }}>
        {error}
      </p>
    );
  if (!onFloor || !raster)
    return (
      <p className="muted" style={{ padding: 16 }}>
        Loading the draft
      </p>
    );

  const focus = ((): [number, number] | null => {
    if (!selection || !saved || !work) return null;
    const xyz =
      selection.kind === "node"
        ? work.nav.nodes.find((n) => n.id === selection.id)?.xyz
        : selection.kind === "place"
          ? work.scene.nodes.find((n) => n.id === selection.id)?.xyz
          : selection.kind === "proposal"
            ? saved.proposals.find((q) => q.id === selection.id)?.xyz
            : selection.kind === "anchor"
              ? saved.anchors.anchors.find((a) => a.id === selection.id)?.xyz
              : undefined;
    return xyz ? [xyz[0], xyz[2]] : null;
  })();

  const toolbar = (canGraph || canPlaces) && !layers.cloud && (
    <div className="toolbar" role="toolbar" aria-label="Editing">
      {canGraph &&
        (["select", "add", "connect"] as const).map((m) => (
          <button
            key={m}
            aria-pressed={mode === m}
            onClick={() => {
              setMode(m);
              setFrom(null);
            }}
          >
            {m === "select"
              ? "Select and move"
              : m === "add"
                ? "Add node"
                : "Connect nodes"}
          </button>
        ))}
      <button onClick={undo} disabled={!history.length} title="Ctrl+Z">
        Undo
      </button>
      <button
        className="primary"
        onClick={save}
        disabled={!dirtyNav && !dirtyScene}
      >
        Save to draft
      </button>
      {canPlaces && (
        <label
          className="button"
          title={
            dirtyScene
              ? "Save or undo the place edits first"
              : "CSV columns: room, day, start, end, label"
          }
        >
          Import timetable CSV{" "}
          <input
            type="file"
            accept=".csv,text/csv"
            disabled={dirtyScene}
            onChange={(e) => {
              const f = e.target.files?.[0];
              e.target.value = "";
              if (f) void importTimetable(f);
            }}
          />
        </label>
      )}
      <span className="muted" aria-live="polite">
        {error ? (
          <span className="error">{error}</span>
        ) : (
          note || (dirtyNav || dirtyScene ? "Unsaved edits" : "")
        )}
      </span>
    </div>
  );

  return (
    <div className="workspace">
      {toolbar}
      <div className="mapbox">
        {layers.cloud ? (
          <Suspense fallback={<p className="muted">Loading the 3D view</p>}>
            <CloudView
              draftId={draft.id}
              floor={floor}
              nodes={onFloor.nodes}
              edges={onFloor.edges}
              showGraph={layers.graph}
            />
          </Suspense>
        ) : (
          <FloorView
            raster={raster.raster}
            imageUrl={raster.url}
            {...onFloor}
            layers={layers}
            selection={selection}
            onSelect={select}
            focus={focus}
            onMapClick={
              canGraph && mode === "add" && work
                ? (x, z) => {
                    const added = edit.addNode(work.nav, floor, x, z, floorY);
                    change({ nav: added.graph });
                    setSelection({ kind: "node", id: added.id });
                  }
                : undefined
            }
            onNodeMoved={
              canGraph && mode === "select" && work
                ? (id, x, z) =>
                    change({ nav: edit.moveNode(work.nav, id, x, z) })
                : undefined
            }
          />
        )}
      </div>
    </div>
  );
}

function NodeDetails({
  node: n,
  edges,
  placesHere,
  canEdit,
  onKind,
  onDelete,
  onSelectPlace,
}: {
  node: NavGraph["nodes"][number];
  edges: number;
  placesHere: { id: string; label: string }[];
  canEdit: boolean;
  onKind: (k: NavNodeKind) => void;
  onDelete: () => void;
  onSelectPlace: (id: string) => void;
}) {
  return (
    <div>
      <dl>
        <dt>Graph node</dt>
        <dd>{n.id}</dd>
        <dt>Position (x, z)</dt>
        <dd>
          {n.xyz[0].toFixed(1)}, {n.xyz[2].toFixed(1)} m, floor {n.floor}
        </dd>
        <dt>Edges</dt>
        <dd>{edges}</dd>
        {placesHere.length > 0 && (
          <>
            <dt>Places on this node</dt>
            <dd>
              {placesHere.map((s) => (
                <button key={s.id} onClick={() => onSelectPlace(s.id)}>
                  {s.label}
                </button>
              ))}
            </dd>
          </>
        )}
      </dl>
      <label>
        Kind{" "}
        <select
          value={n.kind}
          disabled={!canEdit}
          onChange={(e) => onKind(e.target.value as NavNodeKind)}
        >
          {NODE_KINDS.map((k) => (
            <option key={k} value={k}>
              {k.toLowerCase()}
            </option>
          ))}
        </select>
      </label>
      {canEdit && (
        <p>
          <button onClick={onDelete}>Delete node</button>
        </p>
      )}
    </div>
  );
}

function EdgeDetails({
  edge: e,
  canEdit,
  onEdge,
  onReverse,
  onDelete,
}: {
  edge: NavGraph["edges"][number];
  canEdit: boolean;
  onEdge: (patch: edit.EdgePatch) => void;
  onReverse: () => void;
  onDelete: () => void;
}) {
  return (
    <div>
      <dl>
        <dt>Graph edge</dt>
        <dd>
          {e.id}: {e.u} to {e.v}
        </dd>
        <dt>Length</dt>
        <dd>{e.length_m.toFixed(1)} m</dd>
      </dl>
      <div className="row">
        <label>
          Kind{" "}
          <select
            value={e.kind}
            disabled={!canEdit}
            onChange={(ev) => onEdge({ kind: ev.target.value as EdgeKind })}
          >
            {EDGE_KINDS.map((k) => (
              <option key={k} value={k}>
                {k.toLowerCase()}
              </option>
            ))}
          </select>
        </label>
      </div>
      <div className="row">
        <label>
          Width, m{" "}
          <input
            type="number"
            min={0}
            step={0.1}
            value={e.width_m.toFixed(1)}
            disabled={!canEdit}
            onChange={(ev) =>
              onEdge({ width_m: Math.max(0, Number(ev.target.value)) })
            }
            style={{ width: 80 }}
          />
        </label>
      </div>
      <div className="row">
        <label>
          <input
            type="checkbox"
            checked={e.accessible}
            disabled={!canEdit}
            onChange={(ev) => onEdge({ accessible: ev.target.checked })}
          />{" "}
          Step-free
        </label>
      </div>
      <div className="row">
        <label>
          <input
            type="checkbox"
            checked={!e.bidirectional}
            disabled={!canEdit}
            onChange={(ev) => onEdge({ bidirectional: !ev.target.checked })}
          />{" "}
          One-way, {e.u} to {e.v}
        </label>
        {canEdit && !e.bidirectional && (
          <button onClick={onReverse}>Reverse</button>
        )}
      </div>
      {canEdit && (
        <p>
          <button onClick={onDelete}>Delete edge</button>
        </p>
      )}
    </div>
  );
}
