import {
  useEffect,
  useRef,
  useState,
  type PointerEvent,
  type WheelEvent,
} from "react";
import type {
  FloorRaster,
  NavEdge,
  NavNode,
  Proposal,
  SceneNode,
  TextAnchor,
} from "../api/types";
import type { Layers } from "../ui/Shell";
import {
  fitView,
  toMetres,
  toPixel,
  turnedSize,
  turnMatrix,
  turnPoint,
  unturnPoint,
  zoomAbout,
  type Turn,
  type ViewBox,
} from "./geometry";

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

// Sizes in screen pixels; hit areas are larger than what is drawn so a
// click over remote desktop still lands.
const HIT_PX = 11;
const EDGE_HIT_PX = 14;
const DRAG_START_PX = 5;
const LABEL_PX = 12;
const TURN_KEY = "studio.floorTurn";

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
  /** Metres (x, z) to bring into view when the selection changes. */
  focus?: [number, number] | null;
  /** A click on empty map, in metres (x, z). */
  onMapClick?: (x: number, z: number, shift: boolean) => void;
  /** The selected node dragged to (x, z) metres. */
  onNodeMoved?: (id: string, x: number, z: number) => void;
}

function storedTurn(r: FloorRaster): Turn {
  try {
    const v = localStorage.getItem(TURN_KEY);
    if (v !== null && ["0", "1", "2", "3"].includes(v))
      return Number(v) as Turn;
  } catch {
    // Storage may be blocked; fall back to the shape of the floor.
  }
  return r.height_px > r.width_px ? 1 : 0;
}

function selKey(s: Selection): string {
  return s ? `${s.kind}:${s.id}` : "";
}

function parseSel(text: string | undefined): Selection {
  if (!text) return null;
  const i = text.indexOf(":");
  return { kind: text.slice(0, i), id: text.slice(i + 1) } as Selection;
}

/** The 2D plan of one floor: the walkable raster with the graph, text
 * anchors, places and proposals on top. Drag to pan, wheel or the buttons
 * to zoom; the view can be turned to match the building's wall plans. */
export function FloorView(p: FloorViewProps) {
  const { raster: r } = p;
  const box = useRef<HTMLDivElement>(null);
  const svg = useRef<SVGSVGElement>(null);
  const [size, setSize] = useState<{ w: number; h: number } | null>(null);
  const [turn, setTurn] = useState<Turn>(() => storedTurn(r));
  const [chosenView, setView] = useState<ViewBox | null>(null);
  const [dragged, setDragged] = useState<{
    id: string;
    vx: number;
    vy: number;
  } | null>(null);
  const press = useRef<{
    x: number;
    y: number;
    moved: boolean;
    sel: Selection;
    dragNode: boolean;
  } | null>(null);

  useEffect(() => {
    const el = box.current!;
    // A hidden view (the Publish tab) has no size; keep the last one.
    const obs = new ResizeObserver(() => {
      if (el.clientWidth > 0 && el.clientHeight > 0)
        setSize({ w: el.clientWidth, h: el.clientHeight });
    });
    obs.observe(el);
    return () => obs.disconnect();
  }, []);

  const [tw, th] = turnedSize(turn, r.width_px, r.height_px);
  const aspect = size && size.h > 0 ? size.w / size.h : 1.5;
  const view = chosenView ?? fitView(tw, th, aspect, 0.12);
  const unit = size ? Math.max(view.w / size.w, view.h / size.h) : 1;

  // Bring the newly selected item into view if it is off screen.
  const focusKey = p.focus ? `${selKey(p.selection)}@${p.focus.join(",")}` : "";
  const [seenFocus, setSeenFocus] = useState(focusKey);
  if (focusKey !== seenFocus) {
    setSeenFocus(focusKey);
    if (p.focus) {
      const [vx, vy] = V(p.focus[0], p.focus[1]);
      const m = 0.1;
      const inside =
        vx > view.x + view.w * m &&
        vx < view.x + view.w * (1 - m) &&
        vy > view.y + view.h * m &&
        vy < view.y + view.h * (1 - m);
      if (!inside) {
        const v = chosenView ?? view;
        setView({ ...v, x: vx - v.w / 2, y: vy - v.h / 2 });
      }
    }
  }

  /** Metres to view units. */
  function V(x: number, z: number): [number, number] {
    const [px, py] = toPixel(r, x, z);
    return turnPoint(turn, r.width_px, r.height_px, px, py);
  }

  function toViewUnits(e: { clientX: number; clientY: number }) {
    const el = svg.current!;
    const m = el.getScreenCTM?.();
    if (m) {
      const q = new DOMPoint(e.clientX, e.clientY).matrixTransform(m.inverse());
      return [q.x, q.y] as [number, number];
    }
    const b = el.getBoundingClientRect();
    return [
      view.x + ((e.clientX - b.left) / b.width) * view.w,
      view.y + ((e.clientY - b.top) / b.height) * view.h,
    ] as [number, number];
  }

  function toM(vx: number, vy: number): [number, number] {
    const [px, py] = unturnPoint(turn, r.width_px, r.height_px, vx, vy);
    return toMetres(r, px, py);
  }

  function zoom(factor: number, cx?: number, cy?: number) {
    setView(
      zoomAbout(
        view,
        factor,
        cx ?? view.x + view.w / 2,
        cy ?? view.y + view.h / 2,
      ),
    );
  }

  function wheel(e: WheelEvent) {
    const [cx, cy] = toViewUnits(e);
    zoom(e.deltaY > 0 ? 1.2 : 1 / 1.2, cx, cy);
  }

  function turnView() {
    const next = ((turn + 1) % 4) as Turn;
    setTurn(next);
    setView(null);
    try {
      localStorage.setItem(TURN_KEY, String(next));
    } catch {
      // Not remembered; the view still turns.
    }
  }

  function down(e: PointerEvent) {
    if (e.button !== 0) return;
    const target = (e.target as Element).closest?.("[data-sel]");
    const sel = parseSel(target?.getAttribute("data-sel") ?? undefined);
    svg.current?.setPointerCapture?.(e.pointerId);
    press.current = {
      x: e.clientX,
      y: e.clientY,
      moved: false,
      sel,
      // Only the node already selected can be dragged, so a shaky click
      // never moves a node by accident.
      dragNode:
        !!p.onNodeMoved &&
        sel?.kind === "node" &&
        selKey(sel) === selKey(p.selection),
    };
  }

  function move(e: PointerEvent) {
    const d = press.current;
    if (!d) return;
    if (
      !d.moved &&
      Math.abs(e.clientX - d.x) + Math.abs(e.clientY - d.y) < DRAG_START_PX
    )
      return;
    d.moved = true;
    if (d.dragNode && d.sel) {
      const [vx, vy] = toViewUnits(e);
      setDragged({ id: d.sel.id, vx, vy });
      return;
    }
    const dx = (e.clientX - d.x) * unit;
    const dy = (e.clientY - d.y) * unit;
    d.x = e.clientX;
    d.y = e.clientY;
    setView({ ...view, x: view.x - dx, y: view.y - dy });
  }

  function up(e: PointerEvent) {
    const d = press.current;
    press.current = null;
    if (!d) return;
    if (d.moved) {
      if (d.dragNode && d.sel && dragged && p.onNodeMoved) {
        p.onNodeMoved(d.sel.id, ...toM(dragged.vx, dragged.vy));
      }
      setDragged(null);
      return;
    }
    if (d.sel) p.onSelect(d.sel);
    else if (p.onMapClick) p.onMapClick(...toM(...toViewUnits(e)), e.shiftKey);
    else p.onSelect(null);
  }

  const pos = new Map(p.nodes.map((n) => [n.id, V(n.xyz[0], n.xyz[2])]));
  if (dragged) pos.set(dragged.id, [dragged.vx, dragged.vy]);
  const sel = selKey(p.selection);
  const zoomedIn = view.w < tw * 0.55;
  const halo = {
    paintOrder: "stroke" as const,
    stroke: "var(--md-surface)",
    strokeWidth: 3 * unit,
    strokeLinejoin: "round" as const,
  };
  const shownProposals = p.proposals.filter(
    (q) =>
      q.status === "proposed" &&
      (p.layers.proposals || sel === `proposal:${q.id}`),
  );

  return (
    <div ref={box} className="floorview">
      <svg
        ref={svg}
        role="img"
        aria-label={`Floor ${r.floor} plan`}
        viewBox={`${view.x} ${view.y} ${view.w} ${view.h}`}
        onWheel={wheel}
        onPointerDown={down}
        onPointerMove={move}
        onPointerUp={up}
        onPointerCancel={() => {
          press.current = null;
          setDragged(null);
        }}
      >
        <image
          href={p.imageUrl}
          x={0}
          y={0}
          width={r.width_px}
          height={r.height_px}
          transform={turnMatrix(turn, r.width_px, r.height_px) || undefined}
          opacity={0.9}
        />
        {p.layers.graph && (
          <g>
            {p.edges.map((e) => {
              const a = pos.get(e.u);
              const b = pos.get(e.v);
              if (!a || !b) return null;
              const on = sel === `edge:${e.id}`;
              return (
                <g key={e.id} data-sel={`edge:${e.id}`} className="hit">
                  <line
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
                    strokeWidth={(on ? 5 : 2.5) * unit}
                    strokeDasharray={
                      e.kind === "STAIRS"
                        ? `${6 * unit} ${3 * unit}`
                        : undefined
                    }
                  />
                  <line
                    x1={a[0]}
                    y1={a[1]}
                    x2={b[0]}
                    y2={b[1]}
                    stroke="transparent"
                    strokeWidth={EDGE_HIT_PX * unit}
                  >
                    <title>{`Edge ${e.id}: ${e.kind.toLowerCase()}, ${e.length_m.toFixed(1)} m${e.accessible ? "" : ", not step-free"}`}</title>
                  </line>
                </g>
              );
            })}
            {p.nodes.map((n) => {
              const [x, y] = pos.get(n.id)!;
              const on = sel === `node:${n.id}`;
              const big = n.kind !== "CORRIDOR";
              return (
                <g
                  key={n.id}
                  data-sel={`node:${n.id}`}
                  className={on && p.onNodeMoved ? "hit movable" : "hit"}
                >
                  {n.kind === "STAIRS" || n.kind === "LIFT" ? (
                    <rect
                      x={x - (on ? 7 : 5) * unit}
                      y={y - (on ? 7 : 5) * unit}
                      width={(on ? 14 : 10) * unit}
                      height={(on ? 14 : 10) * unit}
                      fill={on ? "var(--md-error)" : NODE_COLOUR[n.kind]}
                      stroke={on ? "var(--md-onSurface)" : "var(--md-surface)"}
                      strokeWidth={1.5 * unit}
                    />
                  ) : (
                    <circle
                      cx={x}
                      cy={y}
                      r={(on ? 7 : big ? 5 : 3) * unit}
                      fill={on ? "var(--md-error)" : NODE_COLOUR[n.kind]}
                      stroke="var(--md-surface)"
                      strokeWidth={1.5 * unit}
                    />
                  )}
                  <circle cx={x} cy={y} r={HIT_PX * unit} fill="transparent">
                    <title>{`${n.kind.toLowerCase()} node ${n.id}`}</title>
                  </circle>
                </g>
              );
            })}
          </g>
        )}
        {p.layers.anchors &&
          p.anchors.map((a) => {
            const [x, y] = V(a.xyz[0], a.xyz[2]);
            const on = sel === `anchor:${a.id}`;
            return (
              <g key={a.id} data-sel={`anchor:${a.id}`} className="hit">
                <rect
                  x={x - 4 * unit}
                  y={y - 4 * unit}
                  width={8 * unit}
                  height={8 * unit}
                  fill={
                    a.kind === "ROOM_CODE"
                      ? "var(--md-primary)"
                      : "var(--md-onSurfaceVariant)"
                  }
                  stroke={on ? "var(--md-error)" : "var(--md-surface)"}
                  strokeWidth={(on ? 3 : 1) * unit}
                />
                <circle cx={x} cy={y} r={HIT_PX * unit} fill="transparent">
                  <title>{`Text read: ${a.text_raw}`}</title>
                </circle>
              </g>
            );
          })}
        {p.layers.places &&
          p.places.map((s) => {
            const [x, y] = V(s.xyz[0], s.xyz[2]);
            const on = sel === `place:${s.id}`;
            const k = (on ? 10 : 7) * unit;
            const room = s.kind === "ROOM";
            return (
              <g key={s.id} data-sel={`place:${s.id}`} className="hit">
                <path
                  d={`M ${x} ${y - k} L ${x + k * 0.7} ${y} L ${x} ${y + k} L ${x - k * 0.7} ${y} Z`}
                  fill={
                    on
                      ? "var(--md-error)"
                      : room
                        ? "var(--md-secondary)"
                        : "var(--md-primary)"
                  }
                  stroke="var(--md-surface)"
                  strokeWidth={1.5 * unit}
                />
                <circle cx={x} cy={y} r={HIT_PX * unit} fill="transparent" />
                {(room || zoomedIn || on) && (
                  <text
                    x={x + 9 * unit}
                    y={y + 4 * unit}
                    fontSize={LABEL_PX * unit}
                    fontWeight={on ? 700 : room ? 600 : 400}
                    fill="var(--md-onSurface)"
                    {...halo}
                  >
                    {s.label}
                  </text>
                )}
              </g>
            );
          })}
        {shownProposals.map((q) => {
          const [x, y] = V(q.xyz[0], q.xyz[2]);
          const on = sel === `proposal:${q.id}`;
          return (
            <g key={q.id} data-sel={`proposal:${q.id}`} className="hit">
              <circle
                cx={x}
                cy={y}
                r={(on ? 12 : 6) * unit}
                fill="none"
                stroke={on ? "var(--md-error)" : "var(--md-secondary)"}
                strokeWidth={(on ? 3.5 : 1.5) * unit}
                strokeDasharray={on ? undefined : `${3 * unit} ${2 * unit}`}
              />
              <circle cx={x} cy={y} r={HIT_PX * unit} fill="transparent" />
              {on && (
                <text
                  x={x + 15 * unit}
                  y={y + 4 * unit}
                  fontSize={LABEL_PX * unit}
                  fontWeight={700}
                  fill="var(--md-error)"
                  {...halo}
                >
                  {`Proposed: ${q.label}`}
                </text>
              )}
            </g>
          );
        })}
        {p.layers.graph &&
          p.selection?.kind === "node" &&
          pos.has(p.selection.id) && (
            // The selected node again, on top, so a place drawn over it
            // does not stop it being dragged.
            <g
              data-sel={`node:${p.selection.id}`}
              className={p.onNodeMoved ? "hit movable" : "hit"}
            >
              <circle
                cx={pos.get(p.selection.id)![0]}
                cy={pos.get(p.selection.id)![1]}
                r={7 * unit}
                fill="var(--md-error)"
                stroke="var(--md-surface)"
                strokeWidth={1.5 * unit}
              />
              <circle
                cx={pos.get(p.selection.id)![0]}
                cy={pos.get(p.selection.id)![1]}
                r={HIT_PX * unit}
                fill="transparent"
              />
            </g>
          )}
      </svg>
      <div className="mapcontrols" role="group" aria-label="View">
        <button
          onClick={() => zoom(1 / 1.5)}
          aria-label="Zoom in"
          title="Zoom in"
        >
          +
        </button>
        <button
          onClick={() => zoom(1.5)}
          aria-label="Zoom out"
          title="Zoom out"
        >
          -
        </button>
        <button onClick={() => setView(null)} title="Show the whole floor">
          Fit
        </button>
        <button onClick={turnView} title="Turn the map a quarter turn">
          Turn
        </button>
      </div>
      <div className="legend" aria-hidden="true">
        <span>
          <i
            style={{ background: "var(--md-secondary)" }}
            className="diamond"
          />
          room
        </span>
        <span>
          <i style={{ background: "var(--md-primary)" }} className="diamond" />
          place
        </span>
        <span>
          <i style={{ background: "var(--md-onSurface)" }} className="dot" />
          junction
        </span>
        <span>
          <i style={{ background: "var(--md-primary)" }} className="dot" />
          door
        </span>
        <span>
          <i style={{ background: "var(--md-error)" }} />
          lift
        </span>
        <span>
          <i style={{ background: "var(--md-secondary)" }} />
          stairs
        </span>
      </div>
    </div>
  );
}
