import { useEffect, useRef, useState } from "react";
import { api, ApiError } from "../api/client";
import type { NavEdge, NavNode } from "../api/types";
import { CloudScene, VIEW, type Colouring } from "./cloudScene";

/** The published version's 3D points of one floor (thinned on the server)
 * with the navigation graph drawn at floor height. Drag to orbit, wheel to
 * zoom, right-drag to pan. The ceiling is cut away so the corridors show
 * from above, and depth shading outlines walls and doors. */
export function CloudView({
  draftId,
  floor,
  nodes,
  edges,
  showGraph,
}: {
  draftId: string;
  floor: number;
  nodes: NavNode[];
  edges: NavEdge[];
  showGraph: boolean;
}) {
  const host = useRef<HTMLDivElement>(null);
  const view = useRef<CloudScene | null>(null);
  const [status, setStatus] = useState("Loading points");
  const [total, setTotal] = useState(0);
  const [shown, setShown] = useState(0);
  const [cutM, setCutM] = useState<number>(VIEW.cutM);
  const [colouring, setColouring] = useState<Colouring>("photo");
  const [shading, setShading] = useState(true);

  useEffect(() => {
    const v = new CloudScene(host.current!, setShown);
    view.current = v;
    let alive = true;
    api
      .points(draftId, floor)
      .then(({ xyz, rgb }) => {
        if (!alive) return;
        v.setPoints(xyz, rgb);
        setTotal(xyz.length / 3);
        setStatus("");
      })
      .catch((e: unknown) =>
        setStatus(e instanceof ApiError ? e.message : "Could not load points"),
      );
    return () => {
      alive = false;
      v.dispose();
      view.current = null;
    };
  }, [draftId, floor]);

  // Declared after the scene's effect, so they run once it exists.
  useEffect(() => {
    view.current?.setGraph(nodes, edges, showGraph);
  }, [draftId, floor, nodes, edges, showGraph]);
  useEffect(() => {
    view.current?.setLook({ cutM, colouring, shading });
  }, [draftId, floor, cutM, colouring, shading]);

  return (
    <div style={{ position: "absolute", inset: 0 }}>
      <div ref={host} style={{ position: "absolute", inset: 0 }} />
      <div
        className="toolbar"
        style={{
          position: "absolute",
          right: 12,
          top: 12,
          borderRadius: 8,
          border: "1px solid var(--md-outline)",
        }}
      >
        <label>
          Ceiling cut{" "}
          <input
            type="range"
            min={VIEW.cutMinM}
            max={VIEW.cutMaxM}
            step={VIEW.cutStepM}
            value={cutM}
            onChange={(e) => setCutM(Number(e.target.value))}
            aria-label="Keep points up to this height above the floor"
          />{" "}
          {cutM.toFixed(1)} m
        </label>
        <label>
          Colour{" "}
          <select
            value={colouring}
            onChange={(e) => setColouring(e.target.value as Colouring)}
          >
            <option value="photo">Photo</option>
            <option value="height">Height</option>
          </select>
        </label>
        <label>
          <input
            type="checkbox"
            checked={shading}
            onChange={(e) => setShading(e.target.checked)}
          />{" "}
          Depth shading
        </label>
        <button
          onClick={() => view.current?.saveImage(`floor-${floor}-3d.png`)}
        >
          Save image
        </button>
      </div>
      <p
        className="muted"
        style={{ position: "absolute", left: 12, bottom: 4 }}
        aria-live="polite"
      >
        {status || `${shown} of ${total} points`}
      </p>
    </div>
  );
}
