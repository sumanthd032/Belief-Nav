import {
  lazy,
  Suspense,
  useCallback,
  useEffect,
  useMemo,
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
import { FloorView, type Selection } from "../views/FloorView";
import type { KeyAction } from "./keys";
import type { WorkspaceProps } from "./Shell";

const CloudView = lazy(() =>
  import("../views/CloudView").then((m) => ({ default: m.CloudView })),
);

interface DraftData {
  nav: NavGraph;
  scene: SceneGraph;
  anchors: TextAnchorSet;
  proposals: Proposal[];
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

/** The centre of Map Studio: one draft on the chosen floor, with the
 * graph editor (S8.4). Edits stay local until Save writes them to the
 * draft; the server checks them against the contract. */
export function Workspace(p: WorkspaceProps) {
  const { draft, floor, layers, setInspector, me, onAction } = p;
  const canEdit = draft.status === "open" && me.can.includes("edit_graph");
  const [data, setData] = useState<DraftData | null>(null);
  const [nav, setNav] = useState<NavGraph | null>(null);
  const [history, setHistory] = useState<NavGraph[]>([]);
  const [raster, setRaster] = useState<{
    url: string;
    raster: FloorRaster;
  } | null>(null);
  const [selection, setSelection] = useState<Selection>(null);
  const [mode, setMode] = useState<Mode>("select");
  const [from, setFrom] = useState<string | null>(null);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    let off = false;
    Promise.all([
      api.navGraph(draft.id),
      api.sceneGraph(draft.id),
      api.textAnchors(draft.id),
      api.proposals(draft.id),
    ])
      .then(([n, scene, anchors, proposals]) => {
        if (off) return;
        setData({ nav: n, scene, anchors, proposals });
        setNav(n);
        setHistory([]);
      })
      .catch((e: unknown) =>
        setError(e instanceof ApiError ? e.message : String(e)),
      );
    return () => {
      off = true;
    };
  }, [draft.id]);

  useEffect(() => {
    let off = false;
    let url = "";
    api
      .floorRaster(draft.id, floor)
      .then((r) => {
        url = r.url;
        if (!off) setRaster(r);
      })
      .catch((e: unknown) =>
        setError(e instanceof ApiError ? e.message : String(e)),
      );
    return () => {
      off = true;
      if (url) URL.revokeObjectURL(url);
    };
  }, [draft.id, floor]);

  const dirty = !!data && !!nav && nav !== data.nav;

  const change = useCallback(
    (next: NavGraph) => {
      if (!nav || next === nav) return;
      setHistory((h) => [...h.slice(-49), nav]);
      setNav(next);
      setMessage("");
    },
    [nav],
  );

  const undo = useCallback(() => {
    setHistory((h) => {
      if (!h.length) return h;
      setNav(h[h.length - 1]);
      return h.slice(0, -1);
    });
  }, []);

  const removeSelected = useCallback(() => {
    if (!nav || !data || !selection || !canEdit) return;
    if (selection.kind === "edge") {
      change(edit.deleteEdge(nav, selection.id));
      setSelection(null);
    } else if (selection.kind === "node") {
      const on = edit.placesOn(data.scene, selection.id);
      if (on.length) {
        setMessage(
          `Move or remove the places on this node first: ${on.join(", ")}`,
        );
        return;
      }
      change(edit.deleteNode(nav, selection.id));
      setSelection(null);
    }
  }, [nav, data, selection, canEdit, change]);

  useEffect(() => {
    onAction((a: KeyAction) => {
      if (a === "delete") removeSelected();
      else if (a === "undo") undo();
    });
  }, [onAction, removeSelected, undo]);

  async function save() {
    if (!nav || !data) return;
    setError("");
    try {
      await api.putNavGraph(draft.id, nav);
      setData({ ...data, nav });
      setHistory([]);
      setMessage("Saved to the draft");
      await p.refreshDraft();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
    }
  }

  const onFloor = useMemo(() => {
    if (!data || !nav) return null;
    const nodes = nav.nodes.filter((n) => n.floor === floor);
    const ids = new Set(nodes.map((n) => n.id));
    return {
      nodes,
      edges: nav.edges.filter((e) => ids.has(e.u) && ids.has(e.v)),
      anchors: data.anchors.anchors.filter((a) => a.floor === floor),
      places: data.scene.nodes.filter(
        (s) => s.floor === floor && s.kind !== "FLOOR",
      ),
      proposals: data.proposals.filter((q) => q.floor === floor),
    };
  }, [data, nav, floor]);

  const floorY = useMemo(() => {
    const ys = (onFloor?.nodes ?? [])
      .map((n) => n.xyz[1])
      .sort((a, b) => a - b);
    return ys.length
      ? ys[Math.floor(ys.length / 2)]
      : (raster?.raster.floor_y_m ?? 0);
  }, [onFloor, raster]);

  function select(s: Selection) {
    if (mode === "connect" && canEdit && nav && s?.kind === "node") {
      if (!from) {
        setFrom(s.id);
        setMessage("Now click the node to connect to");
      } else {
        change(edit.connect(nav, from, s.id));
        setFrom(null);
        setMessage("Connected");
      }
    }
    setSelection(s);
  }

  useEffect(() => {
    if (!data || !nav || !selection) {
      setInspector(null);
      return;
    }
    setInspector(
      <Details
        data={{ ...data, nav }}
        selection={selection}
        draftId={draft.id}
        canEdit={canEdit}
        onNodeKind={(id, k) => change(edit.setNodeKind(nav, id, k))}
        onEdge={(id, patch) => change(edit.setEdge(nav, id, patch))}
        onReverse={(id) => change(edit.reverseEdge(nav, id))}
        onDelete={removeSelected}
      />,
    );
  }, [
    data,
    nav,
    selection,
    draft.id,
    canEdit,
    change,
    removeSelected,
    setInspector,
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

  const toolbar = canEdit && !layers.cloud && (
    <div className="toolbar" role="toolbar" aria-label="Graph editing">
      {(["select", "add", "connect"] as const).map((m) => (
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
      <button className="primary" onClick={save} disabled={!dirty}>
        Save to draft
      </button>
      <span className="muted" aria-live="polite">
        {error ? (
          <span className="error">{error}</span>
        ) : (
          message || (dirty ? "Unsaved edits" : "")
        )}
      </span>
    </div>
  );

  return (
    <>
      {toolbar}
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
          onMapClick={
            canEdit && mode === "add" && nav
              ? (x, z) => {
                  const added = edit.addNode(nav, floor, x, z, floorY);
                  change(added.graph);
                  setSelection({ kind: "node", id: added.id });
                }
              : undefined
          }
          onNodeMoved={
            canEdit && mode === "select" && nav
              ? (id, x, z) => change(edit.moveNode(nav, id, x, z))
              : undefined
          }
        />
      )}
    </>
  );
}

function Details({
  data,
  selection,
  draftId,
  canEdit,
  onNodeKind,
  onEdge,
  onReverse,
  onDelete,
}: {
  data: DraftData;
  selection: NonNullable<Selection>;
  draftId: string;
  canEdit: boolean;
  onNodeKind: (id: string, k: NavNodeKind) => void;
  onEdge: (id: string, patch: edit.EdgePatch) => void;
  onReverse: (id: string) => void;
  onDelete: () => void;
}) {
  const f = (v: number) => v.toFixed(1);
  if (selection.kind === "node") {
    const n = data.nav.nodes.find((x) => x.id === selection.id);
    if (!n) return null;
    const deg = data.nav.edges.filter(
      (e) => e.u === n.id || e.v === n.id,
    ).length;
    return (
      <div>
        <dl>
          <dt>Graph node</dt>
          <dd>{n.id}</dd>
          <dt>Position (x, z)</dt>
          <dd>
            {f(n.xyz[0])}, {f(n.xyz[2])} m, floor {n.floor}
          </dd>
          <dt>Edges</dt>
          <dd>{deg}</dd>
        </dl>
        <label>
          Kind{" "}
          <select
            value={n.kind}
            disabled={!canEdit}
            onChange={(e) => onNodeKind(n.id, e.target.value as NavNodeKind)}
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
  if (selection.kind === "edge") {
    const e = data.nav.edges.find((x) => x.id === selection.id);
    if (!e) return null;
    return (
      <div>
        <dl>
          <dt>Graph edge</dt>
          <dd>
            {e.id}: {e.u} to {e.v}
          </dd>
          <dt>Length</dt>
          <dd>{f(e.length_m)} m</dd>
        </dl>
        <div className="row">
          <label>
            Kind{" "}
            <select
              value={e.kind}
              disabled={!canEdit}
              onChange={(ev) =>
                onEdge(e.id, { kind: ev.target.value as EdgeKind })
              }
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
                onEdge(e.id, { width_m: Math.max(0, Number(ev.target.value)) })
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
              onChange={(ev) => onEdge(e.id, { accessible: ev.target.checked })}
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
              onChange={(ev) =>
                onEdge(e.id, { bidirectional: !ev.target.checked })
              }
            />{" "}
            One-way, {e.u} to {e.v}
          </label>
          {canEdit && !e.bidirectional && (
            <button onClick={() => onReverse(e.id)}>Reverse</button>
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
  if (selection.kind === "place") {
    const s = data.scene.nodes.find((x) => x.id === selection.id);
    if (!s) return null;
    return (
      <dl>
        <dt>{s.kind === "ROOM" ? "Room" : "Place"}</dt>
        <dd>{s.label}</dd>
        <dt>Also called</dt>
        <dd>{s.aliases?.length ? s.aliases.join(", ") : "nothing else"}</dd>
        <dt>Visitors</dt>
        <dd>
          {s.knowledge?.access === "RESTRICTED" ? "hidden" : "can find it"}
        </dd>
      </dl>
    );
  }
  if (selection.kind === "anchor") {
    const a = data.anchors.anchors.find((x) => x.id === selection.id);
    if (!a) return null;
    return (
      <dl>
        <dt>Text read</dt>
        <dd>{a.text_raw}</dd>
        <dt>Kind</dt>
        <dd>{a.kind.toLowerCase().replace("_", " ")}</dd>
        <dt>Seen in</dt>
        <dd>
          {a.n_obs} views, legible to {f(a.legibility_m)} m
        </dd>
      </dl>
    );
  }
  const q = data.proposals.find((x) => x.id === selection.id);
  if (!q) return null;
  return <ProposalCard proposal={q} draftId={draftId} />;
}

export function ProposalCard({
  proposal,
  draftId,
}: {
  proposal: Proposal;
  draftId: string;
}) {
  const [img, setImg] = useState("");
  useEffect(() => {
    let url = "";
    api
      .blobUrl(api.cropUrl(draftId, proposal.id))
      .then((u) => {
        url = u;
        setImg(u);
      })
      .catch(() => setImg(""));
    return () => {
      if (url) URL.revokeObjectURL(url);
    };
  }, [draftId, proposal.id]);
  return (
    <div>
      <p>
        <strong>Proposed: {proposal.label}</strong>
      </p>
      {img ? (
        <img
          src={img}
          alt={`Best view of the proposed ${proposal.label}`}
          style={{ maxWidth: "100%" }}
        />
      ) : (
        <p className="muted">No image</p>
      )}
      <p className="muted">
        Seen in {proposal.n_views} views; detector score{" "}
        {proposal.score_max.toFixed(2)} (not a probability). Status:{" "}
        {proposal.status}.
      </p>
    </div>
  );
}
