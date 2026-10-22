import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { api, ApiError } from "../api/client";
import type { NavEdge, NavNode } from "../api/types";

/** The published version's 3D points of one floor (thinned on the server)
 * with the navigation graph drawn at floor height. Drag to orbit, wheel to
 * zoom, right-drag to pan. */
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
  const [status, setStatus] = useState("Loading points");

  useEffect(() => {
    const el = host.current!;
    const renderer = new THREE.WebGLRenderer({ antialias: true });
    renderer.setPixelRatio(window.devicePixelRatio);
    el.appendChild(renderer.domElement);
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(
      getComputedStyle(el).getPropertyValue("--md-surfaceVariant") || "#eeeeee",
    );
    const camera = new THREE.PerspectiveCamera(55, 1, 0.1, 500);
    const controls = new OrbitControls(camera, renderer.domElement);
    let frame = 0;
    let alive = true;

    const resize = () => {
      const { clientWidth: w, clientHeight: h } = el;
      renderer.setSize(w, h);
      camera.aspect = w / Math.max(h, 1);
      camera.updateProjectionMatrix();
    };
    resize();
    const obs = new ResizeObserver(resize);
    obs.observe(el);

    api
      .points(draftId, floor)
      .then(({ xyz, rgb }) => {
        if (!alive) return;
        const g = new THREE.BufferGeometry();
        g.setAttribute("position", new THREE.BufferAttribute(xyz, 3));
        g.setAttribute("color", new THREE.BufferAttribute(rgb, 3, true));
        scene.add(
          new THREE.Points(
            g,
            new THREE.PointsMaterial({ size: 0.05, vertexColors: true }),
          ),
        );
        // Frame the bulk of the points: a few stray ones far away must not
        // shrink the building to a dot.
        const s = robustSphere(xyz);
        controls.target.copy(s.center);
        camera.position
          .copy(s.center)
          .add(new THREE.Vector3(0, s.radius * 1.2, s.radius * 0.8));
        controls.update();
        setStatus(`${xyz.length / 3} points`);
      })
      .catch((e: unknown) =>
        setStatus(e instanceof ApiError ? e.message : "Could not load points"),
      );

    if (showGraph) {
      const at = new Map(nodes.map((n) => [n.id, n]));
      const pts: number[] = [];
      for (const e of edges) {
        const a = at.get(e.u);
        const b = at.get(e.v);
        if (a && b)
          pts.push(
            a.xyz[0],
            a.xyz[1] + 0.05,
            a.xyz[2],
            b.xyz[0],
            b.xyz[1] + 0.05,
            b.xyz[2],
          );
      }
      const lg = new THREE.BufferGeometry();
      lg.setAttribute("position", new THREE.Float32BufferAttribute(pts, 3));
      scene.add(
        new THREE.LineSegments(
          lg,
          new THREE.LineBasicMaterial({ color: 0x00796b }),
        ),
      );
    }

    const loop = () => {
      frame = requestAnimationFrame(loop);
      controls.update();
      renderer.render(scene, camera);
    };
    loop();
    return () => {
      alive = false;
      cancelAnimationFrame(frame);
      obs.disconnect();
      controls.dispose();
      renderer.dispose();
      el.removeChild(renderer.domElement);
    };
  }, [draftId, floor, nodes, edges, showGraph]);

  return (
    <div style={{ position: "absolute", inset: 0 }}>
      <div ref={host} style={{ position: "absolute", inset: 0 }} />
      <p
        className="muted"
        style={{ position: "absolute", left: 12, bottom: 4 }}
        aria-live="polite"
      >
        {status}
      </p>
    </div>
  );
}

/** Centre (per-axis median) and radius (95th percentile distance) of the
 * points, so outliers do not set the view. */
export function robustSphere(xyz: Float32Array): {
  center: THREE.Vector3;
  radius: number;
} {
  const n = xyz.length / 3;
  if (n === 0) return { center: new THREE.Vector3(), radius: 1 };
  const median = (axis: number) => {
    const v = Array.from({ length: n }, (_, i) => xyz[3 * i + axis]).sort(
      (a, b) => a - b,
    );
    return v[Math.floor(n / 2)];
  };
  const center = new THREE.Vector3(median(0), median(1), median(2));
  const d = Array.from({ length: n }, (_, i) =>
    Math.hypot(
      xyz[3 * i] - center.x,
      xyz[3 * i + 1] - center.y,
      xyz[3 * i + 2] - center.z,
    ),
  ).sort((a, b) => a - b);
  return { center, radius: Math.max(d[Math.floor(n * 0.95)], 1) };
}
