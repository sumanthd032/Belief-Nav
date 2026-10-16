import { useEffect, useMemo, useState } from "react";
import { api, ApiError } from "../api/client";
import type {
  FloorRaster,
  NavGraph,
  Proposal,
  SceneGraph,
  TextAnchorSet,
} from "../api/types";
import { CloudView } from "../views/CloudView";
import { FloorView, type Selection } from "../views/FloorView";
import type { WorkspaceProps } from "./Shell";

interface DraftData {
  nav: NavGraph;
  scene: SceneGraph;
  anchors: TextAnchorSet;
  proposals: Proposal[];
}

/** The centre of Map Studio: one draft's data on the chosen floor. */
export function Workspace(p: WorkspaceProps) {
  const { draft, floor, layers, setInspector } = p;
  const [data, setData] = useState<DraftData | null>(null);
  const [raster, setRaster] = useState<{
    url: string;
    raster: FloorRaster;
  } | null>(null);
  const [selection, setSelection] = useState<Selection>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let off = false;
    Promise.all([
      api.navGraph(draft.id),
      api.sceneGraph(draft.id),
      api.textAnchors(draft.id),
      api.proposals(draft.id),
    ])
      .then(([nav, scene, anchors, proposals]) => {
        if (!off) setData({ nav, scene, anchors, proposals });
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

  const onFloor = useMemo(() => {
    if (!data) return null;
    const nodes = data.nav.nodes.filter((n) => n.floor === floor);
    const ids = new Set(nodes.map((n) => n.id));
    return {
      nodes,
      edges: data.nav.edges.filter((e) => ids.has(e.u) && ids.has(e.v)),
      anchors: data.anchors.anchors.filter((a) => a.floor === floor),
      places: data.scene.nodes.filter(
        (s) => s.floor === floor && s.kind !== "FLOOR",
      ),
      proposals: data.proposals.filter((q) => q.floor === floor),
    };
  }, [data, floor]);

  useEffect(() => {
    if (!data || !selection) {
      setInspector(null);
      return;
    }
    setInspector(
      <Details data={data} selection={selection} draftId={draft.id} />,
    );
  }, [data, selection, draft.id, setInspector]);

  if (error)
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
  if (layers.cloud)
    return (
      <CloudView
        draftId={draft.id}
        floor={floor}
        nodes={onFloor.nodes}
        edges={onFloor.edges}
        showGraph={layers.graph}
      />
    );
  return (
    <FloorView
      raster={raster.raster}
      imageUrl={raster.url}
      {...onFloor}
      layers={layers}
      selection={selection}
      onSelect={setSelection}
    />
  );
}

function Details({
  data,
  selection,
  draftId,
}: {
  data: DraftData;
  selection: NonNullable<Selection>;
  draftId: string;
}) {
  const f = (v: number) => v.toFixed(1);
  if (selection.kind === "node") {
    const n = data.nav.nodes.find((x) => x.id === selection.id);
    if (!n) return null;
    const deg = data.nav.edges.filter(
      (e) => e.u === n.id || e.v === n.id,
    ).length;
    return (
      <dl>
        <dt>Graph node</dt>
        <dd>{n.id}</dd>
        <dt>Kind</dt>
        <dd>{n.kind.toLowerCase()}</dd>
        <dt>Position (x, z)</dt>
        <dd>
          {f(n.xyz[0])}, {f(n.xyz[2])} m, floor {n.floor}
        </dd>
        <dt>Edges</dt>
        <dd>{deg}</dd>
      </dl>
    );
  }
  if (selection.kind === "edge") {
    const e = data.nav.edges.find((x) => x.id === selection.id);
    if (!e) return null;
    return (
      <dl>
        <dt>Graph edge</dt>
        <dd>{e.id}</dd>
        <dt>Kind</dt>
        <dd>{e.kind.toLowerCase()}</dd>
        <dt>Length, width</dt>
        <dd>
          {f(e.length_m)} m, {f(e.width_m)} m
        </dd>
        <dt>Step-free</dt>
        <dd>{e.accessible ? "yes" : "no"}</dd>
        <dt>Both directions</dt>
        <dd>{e.bidirectional ? "yes" : "no, one-way"}</dd>
      </dl>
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
        <dt>Hours</dt>
        <dd>
          {s.knowledge?.hours?.length
            ? s.knowledge.hours.map((h) => `${h.open} to ${h.close}`).join("; ")
            : "not set"}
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
