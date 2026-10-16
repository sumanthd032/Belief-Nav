import { useRef, useState, type PointerEvent, type WheelEvent } from "react";
import type {
  FloorRaster,
  NavEdge,
  NavNode,
  Proposal,
  SceneNode,
  TextAnchor,
} from "../api/types";
import type { Layers } from "../ui/Shell";
import { toMetres, toPixel, zoomAbout, type ViewBox } from "./geometry";

export type Selection =
  | { kind: "node"; id: string }
  | { kind: "edge"; id: string }
  | { kind: "place"; id: string }
  | { kind: "anchor"; id: string }
  | { kind: "proposal"; id: string }
  | null;

const NODE_COLOUR: Record<string, string> = {
  JUNCTION: "var(--md-onSurface)",
  CORRIDOR: "var(--md-outline)",
  DOOR: "var(--md-primary)",
  LIFT: "var(--md-error)",
  STAIRS: "var(--md-secondary)",
  POI: "var(--md-primary)",
  ENTRANCE: "var(--md-secondary)",
};

export interface FloorViewProps {
  raster: FloorRaster;
  imageUrl: string;
  nodes: NavNode[];
  edges: NavEdge[];
  anchors: TextAnchor[];
  places: SceneNode[];
  proposals: Proposal[];
  layers: Layers;
  selection: Selection;
  onSelect: (s: Selection) => void;
  /** A click on empty map, in metres (x, z). */
  onMapClick?: (x: number, z: number, shift: boolean) => void;
  /** A node dragged to (x, z) metres. */
  onNodeMoved?: (id: string, x: number, z: number) => void;
}

/** The 2D plan of one floor: the walkable raster with the graph, text
 * anchors, places and proposals on top. Drag to pan, wheel to zoom. */
export function FloorView(p: FloorViewProps) {
  const { raster: r } = p;
  const svg = useRef<SVGSVGElement>(null);
  const [view, setView] = useState<ViewBox>({
    x: 0,
    y: 0,
    w: r.width_px,
    h: r.height_px,
  });
  const drag = useRef<{
    x: number;
    y: number;
    moved: boolean;
    node?: string;
  } | null>(null);
  const [dragged, setDragged] = useState<{
    id: string;
    px: number;
    py: number;
  } | null>(null);
  const pos = new Map(
    p.nodes.map((n) => [n.id, toPixel(r, n.xyz[0], n.xyz[2])]),
  );
  if (dragged) pos.set(dragged.id, [dragged.px, dragged.py]);
  const unit = view.w / 600; // marker size in view units, constant on screen

  function toView(e: { clientX: number; clientY: number }): [number, number] {
    const el = svg.current!;
    const b = el.getBoundingClientRect();
    return [
      view.x + ((e.clientX - b.left) / b.width) * view.w,
      view.y + ((e.clientY - b.top) / b.height) * view.h,
    ];
  }

  function wheel(e: WheelEvent) {
    const [cx, cy] = toView(e);
    setView((v) => zoomAbout(v, e.deltaY > 0 ? 1.2 : 1 / 1.2, cx, cy));
  }

  function down(e: PointerEvent, node?: string) {
    e.stopPropagation();
    (e.target as Element).setPointerCapture?.(e.pointerId);
    drag.current = { x: e.clientX, y: e.clientY, moved: false, node };
  }

  function move(e: PointerEvent) {
    const d = drag.current;
    if (!d) return;
    if (Math.abs(e.clientX - d.x) + Math.abs(e.clientY - d.y) > 3)
      d.moved = true;
    if (!d.moved) return;
    if (d.node && p.onNodeMoved) {
      const [px, py] = toView(e);
      setDragged({ id: d.node, px, py });
      return;
    }
    const b = svg.current!.getBoundingClientRect();
    const dx = ((e.clientX - d.x) / b.width) * view.w;
    const dy = ((e.clientY - d.y) / b.height) * view.h;
    d.x = e.clientX;
    d.y = e.clientY;
    setView((v) => ({ ...v, x: v.x - dx, y: v.y - dy }));
  }

  function up(e: PointerEvent) {
    const d = drag.current;
    drag.current = null;
    if (d?.node && d.moved && dragged && p.onNodeMoved) {
      const [x, z] = toMetres(r, dragged.px, dragged.py);
      p.onNodeMoved(d.node, x, z);
      setDragged(null);
      return;
    }
    setDragged(null);
    if (d && !d.moved) {
      if (d.node) p.onSelect({ kind: "node", id: d.node });
      else if (p.onMapClick) {
        const [x, z] = toMetres(r, ...toView(e));
        p.onMapClick(x, z, e.shiftKey);
      } else p.onSelect(null);
    }
  }

  const sel = p.selection;
  return (
    <svg
      ref={svg}
      role="img"
      aria-label={`Floor ${r.floor} plan`}
      viewBox={`${view.x} ${view.y} ${view.w} ${view.h}`}
      style={{
        width: "100%",
        height: "100%",
        background: "var(--md-surfaceVariant)",
        touchAction: "none",
      }}
      onWheel={wheel}
      onPointerDown={(e) => down(e)}
      onPointerMove={move}
      onPointerUp={up}
    >
      <image
        href={p.imageUrl}
        x={0}
        y={0}
        width={r.width_px}
        height={r.height_px}
        opacity={0.9}
      />
      {p.layers.graph && (
        <g>
          {p.edges.map((e) => {
            const a = pos.get(e.u);
            const b = pos.get(e.v);
            if (!a || !b) return null;
            const on = sel?.kind === "edge" && sel.id === e.id;
            return (
              <line
                key={e.id}
                x1={a[0]}
                y1={a[1]}
                x2={b[0]}
                y2={b[1]}
                stroke={
                  on
                    ? "var(--md-error)"
                    : e.accessible
                      ? "var(--md-primary)"
                      : "var(--md-secondary)"
                }
                strokeWidth={(on ? 3 : 1.6) * unit}
                strokeDasharray={
                  e.kind === "STAIRS" ? `${4 * unit} ${2 * unit}` : undefined
                }
                onPointerDown={(ev) => ev.stopPropagation()}
                onPointerUp={(ev) => {
                  ev.stopPropagation();
                  p.onSelect({ kind: "edge", id: e.id });
                }}
                style={{ cursor: "pointer" }}
              >
                <title>{`${e.kind} ${e.length_m.toFixed(1)} m${e.accessible ? "" : ", not step-free"}`}</title>
              </line>
            );
          })}
          {p.nodes.map((n) => {
            const [x, y] = pos.get(n.id)!;
            const on = sel?.kind === "node" && sel.id === n.id;
            const big = n.kind !== "CORRIDOR";
            return (
              <circle
                key={n.id}
                cx={x}
                cy={y}
                r={(on ? 5 : big ? 3.5 : 2) * unit}
                fill={NODE_COLOUR[n.kind]}
                stroke={on ? "var(--md-error)" : "none"}
                strokeWidth={1.5 * unit}
                onPointerDown={(e) => down(e, n.id)}
                style={{ cursor: p.onNodeMoved ? "move" : "pointer" }}
              >
                <title>{`${n.kind} ${n.id}`}</title>
              </circle>
            );
          })}
        </g>
      )}
      {p.layers.anchors &&
        p.anchors.map((a) => {
          const [x, y] = toPixel(r, a.xyz[0], a.xyz[2]);
          const on = sel?.kind === "anchor" && sel.id === a.id;
          return (
            <rect
              key={a.id}
              x={x - 2.5 * unit}
              y={y - 2.5 * unit}
              width={5 * unit}
              height={5 * unit}
              fill={
                a.kind === "ROOM_CODE"
                  ? "var(--md-primary)"
                  : "var(--md-onSurfaceVariant)"
              }
              stroke={on ? "var(--md-error)" : "none"}
              strokeWidth={1.5 * unit}
              onPointerDown={(e) => e.stopPropagation()}
              onPointerUp={(e) => {
                e.stopPropagation();
                p.onSelect({ kind: "anchor", id: a.id });
              }}
              style={{ cursor: "pointer" }}
            >
              <title>{a.text_raw}</title>
            </rect>
          );
        })}
      {p.layers.places &&
        p.places.map((s) => {
          const [x, y] = toPixel(r, s.xyz[0], s.xyz[2]);
          const on = sel?.kind === "place" && sel.id === s.id;
          return (
            <g
              key={s.id}
              onPointerDown={(e) => e.stopPropagation()}
              onPointerUp={(e) => {
                e.stopPropagation();
                p.onSelect({ kind: "place", id: s.id });
              }}
              style={{ cursor: "pointer" }}
            >
              <path
                d={`M ${x} ${y - 6 * unit} L ${x + 4 * unit} ${y} L ${x} ${y + 6 * unit} L ${x - 4 * unit} ${y} Z`}
                fill={on ? "var(--md-error)" : "var(--md-secondary)"}
              />
              <text
                x={x + 6 * unit}
                y={y + 3 * unit}
                fontSize={9 * unit}
                fill="var(--md-onSurface)"
              >
                {s.label}
              </text>
            </g>
          );
        })}
      {p.layers.places &&
        p.proposals
          .filter((q) => q.status === "proposed")
          .map((q) => {
            const [x, y] = toPixel(r, q.xyz[0], q.xyz[2]);
            const on = sel?.kind === "proposal" && sel.id === q.id;
            return (
              <circle
                key={q.id}
                cx={x}
                cy={y}
                r={(on ? 6 : 4) * unit}
                fill="none"
                stroke={on ? "var(--md-error)" : "var(--md-secondary)"}
                strokeWidth={1.5 * unit}
                strokeDasharray={`${2 * unit} ${1.5 * unit}`}
                onPointerDown={(e) => e.stopPropagation()}
                onPointerUp={(e) => {
                  e.stopPropagation();
                  p.onSelect({ kind: "proposal", id: q.id });
                }}
                style={{ cursor: "pointer" }}
              >
                <title>{`Proposed ${q.label}`}</title>
              </circle>
            );
          })}
    </svg>
  );
}
