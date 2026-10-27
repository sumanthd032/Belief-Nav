import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { LineMaterial } from "three/addons/lines/LineMaterial.js";
import { LineSegments2 } from "three/addons/lines/LineSegments2.js";
import { LineSegmentsGeometry } from "three/addons/lines/LineSegmentsGeometry.js";
import type { NavEdge, NavNode } from "../api/types";
import { tokens } from "../theme/tokens";

/** The look of the 3D view, in one place. Lengths in metres unless the name
 * says pixels. */
export const VIEW = {
  /** Dark ground in every theme: coloured points read best on it. */
  background: tokens.color.dark.surface,
  pointSizeM: 0.08,
  /** Far points still cover this many CSS pixels, so a sparse map reads as
   * surfaces rather than dust. */
  minPointPx: 2.5,
  /** Default height kept above the floor; the ceiling hides the corridors. */
  cutM: 2.2,
  cutMinM: 0.8,
  cutMaxM: 3.5,
  cutStepM: 0.1,
  /** Eye-dome lighting: darkens a point where its neighbours on screen lie
   * nearer, so walls, doors and corridor edges stand out. */
  edlStrength: 0.6,
  edlRadiusPx: 1.6,
  graphColor: tokens.brand.tealLight,
  graphWidthPx: 3,
  nodePx: 7,
  /** Height colours run from the floor to this height above it. */
  heightSpanM: 2.5,
  /** Grey floor to amber top, so the teal graph stays distinct. */
  heightLow: tokens.brand.offline,
  heightHigh: tokens.brand.amber,
  /** Without nodes the floor is this quantile of the point heights. */
  floorQuantile: 0.1,
  /** Saved images have this many times the screen's pixels. */
  exportScale: 2,
  fovDeg: 50,
  /** The first view looks down at the floor from this direction, far
   * enough back that the whole floor fits with this margin. */
  viewFrom: [0.45, 0.8, 0.55],
  frameMargin: 0.9,
  /** The graph is lifted a little so the floor points do not cover it. */
  graphLiftM: 0.05,
} as const;

export type Colouring = "photo" | "height";

export interface Look {
  cutM: number;
  colouring: Colouring;
  shading: boolean;
}

/** The floor's height: the median of its graph nodes, else a low quantile of
 * the points (the floor is the lowest dense layer). */
export function floorLevel(xyz: Float32Array, nodes: NavNode[]): number {
  const ys = nodes.length
    ? nodes.map((n) => n.xyz[1])
    : Array.from({ length: xyz.length / 3 }, (_, i) => xyz[3 * i + 1]);
  if (ys.length === 0) return 0;
  ys.sort((a, b) => a - b);
  const q = nodes.length ? 0.5 : VIEW.floorQuantile;
  return ys[Math.min(ys.length - 1, Math.floor(ys.length * q))];
}

/** The points at or below yMax, with their colours. */
export function cutAbove(
  xyz: Float32Array,
  rgb: Uint8Array,
  yMax: number,
): { xyz: Float32Array; rgb: Uint8Array } {
  const n = xyz.length / 3;
  let k = 0;
  for (let i = 0; i < n; i++) if (xyz[3 * i + 1] <= yMax) k++;
  const outXyz = new Float32Array(3 * k);
  const outRgb = new Uint8Array(3 * k);
  for (let i = 0, j = 0; i < n; i++) {
    if (xyz[3 * i + 1] > yMax) continue;
    outXyz.set(xyz.subarray(3 * i, 3 * i + 3), 3 * j);
    outRgb.set(rgb.subarray(3 * i, 3 * i + 3), 3 * j);
    j++;
  }
  return { xyz: outXyz, rgb: outRgb };
}

/** sRGB byte to linear light, which three.js expects for vertex colours. */
const LINEAR = Float32Array.from({ length: 256 }, (_, v) => {
  const c = v / 255;
  return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
});

/** Linear vertex colours: the photo colours, or a ramp over the height above
 * the floor. */
export function vertexColours(
  xyz: Float32Array,
  rgb: Uint8Array,
  colouring: Colouring,
  floorY: number,
): Float32Array {
  const out = new Float32Array(rgb.length);
  if (colouring === "photo") {
    for (let i = 0; i < rgb.length; i++) out[i] = LINEAR[rgb[i]];
    return out;
  }
  const lo = new THREE.Color(VIEW.heightLow);
  const hi = new THREE.Color(VIEW.heightHigh);
  const c = new THREE.Color();
  for (let i = 0; i < xyz.length / 3; i++) {
    const t = Math.min(
      1,
      Math.max(0, (xyz[3 * i + 1] - floorY) / VIEW.heightSpanM),
    );
    c.copy(lo).lerp(hi, t);
    out[3 * i] = c.r;
    out[3 * i + 1] = c.g;
    out[3 * i + 2] = c.b;
  }
  return out;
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

const EDL_VERTEX = `
varying vec2 vUv;
void main() {
  vUv = uv;
  gl_Position = vec4(position.xy, 0.0, 1.0);
}`;

// Neighbours with no point add nothing, so the gaps of a sparse map do not
// turn every point into a dark outline.
const EDL_FRAGMENT = `
#include <packing>
uniform sampler2D tColor;
uniform sampler2D tDepth;
uniform vec2 texel;
uniform float near;
uniform float far;
uniform float strength;
uniform float radius;
varying vec2 vUv;
float logDepth(float d) {
  return log2(max(-perspectiveDepthToViewZ(d, near, far), 1e-4));
}
void main() {
  vec4 colour = texture2D(tColor, vUv);
  float d0 = texture2D(tDepth, vUv).x;
  if (d0 < 1.0) {
    float l0 = logDepth(d0);
    float sum = 0.0;
    for (int i = 0; i < 8; i++) {
      float a = float(i) * 0.78539816;
      float dn = texture2D(tDepth, vUv + vec2(cos(a), sin(a)) * radius * texel).x;
      if (dn < 1.0) sum += max(0.0, l0 - logDepth(dn));
    }
    colour.rgb *= exp(-sum / 8.0 * 300.0 * strength);
  }
  gl_FragColor = colour;
  #include <colorspace_fragment>
}`;

function discTexture(): THREE.Texture {
  const size = 64;
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = size;
  const g = canvas.getContext("2d")!;
  g.fillStyle = "#ffffff";
  g.beginPath();
  g.arc(size / 2, size / 2, size / 2 - 1, 0, 2 * Math.PI);
  g.fill();
  return new THREE.CanvasTexture(canvas);
}

/** The 3D view of one floor: its map points, the navigation graph on the
 * floor, orbit controls, eye-dome shading and image export. */
export class CloudScene {
  private readonly renderer: THREE.WebGLRenderer;
  private readonly scene = new THREE.Scene();
  private readonly camera: THREE.PerspectiveCamera;
  private readonly controls: OrbitControls;
  private readonly target: THREE.WebGLRenderTarget;
  private readonly post = new THREE.Scene();
  private readonly postCamera = new THREE.OrthographicCamera(
    -1,
    1,
    1,
    -1,
    0,
    1,
  );
  private readonly edl: THREE.ShaderMaterial;
  private readonly disc = discTexture();
  private readonly pointMaterial: THREE.PointsMaterial;
  private readonly lineMaterial: LineMaterial;
  private readonly observer: ResizeObserver;
  private points: THREE.Points | null = null;
  private graph: THREE.Object3D[] = [];
  private raw: { xyz: Float32Array; rgb: Uint8Array } | null = null;
  private nodes: NavNode[] = [];
  private look: Look = { cutM: VIEW.cutM, colouring: "photo", shading: true };
  private framed = false;
  private readonly minPx = { value: 1 };
  private frame = 0;
  /** onShown hears how many points are kept after each cut. */
  constructor(
    private readonly host: HTMLElement,
    private readonly onShown: (n: number) => void = () => {},
  ) {
    this.renderer = new THREE.WebGLRenderer({ antialias: true });
    this.renderer.setPixelRatio(window.devicePixelRatio);
    host.appendChild(this.renderer.domElement);
    this.scene.background = new THREE.Color(VIEW.background);
    this.camera = new THREE.PerspectiveCamera(VIEW.fovDeg, 1, 0.1, 500);
    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.enableDamping = true;
    this.target = new THREE.WebGLRenderTarget(1, 1, {
      depthTexture: new THREE.DepthTexture(1, 1),
    });
    this.edl = new THREE.ShaderMaterial({
      uniforms: {
        tColor: { value: this.target.texture },
        tDepth: { value: this.target.depthTexture },
        texel: { value: new THREE.Vector2(1, 1) },
        near: { value: this.camera.near },
        far: { value: this.camera.far },
        strength: { value: VIEW.edlStrength },
        radius: { value: VIEW.edlRadiusPx },
      },
      vertexShader: EDL_VERTEX,
      fragmentShader: EDL_FRAGMENT,
      depthTest: false,
      depthWrite: false,
    });
    this.post.add(new THREE.Mesh(new THREE.PlaneGeometry(2, 2), this.edl));
    this.pointMaterial = new THREE.PointsMaterial({
      size: VIEW.pointSizeM,
      sizeAttenuation: true,
      vertexColors: true,
      map: this.disc,
      alphaTest: 0.5,
    });
    this.pointMaterial.onBeforeCompile = (shader) => {
      shader.uniforms.minPx = this.minPx;
      shader.vertexShader = shader.vertexShader
        .replace(
          "uniform float size;",
          "uniform float size;\nuniform float minPx;",
        )
        .replace(
          "#include <fog_vertex>",
          "gl_PointSize = max(gl_PointSize, minPx);\n#include <fog_vertex>",
        );
    };
    this.lineMaterial = new LineMaterial({
      color: VIEW.graphColor,
      linewidth: VIEW.graphWidthPx,
      // The graph is what a reviewer checks: it stays visible through walls.
      depthTest: false,
    });
    this.resize();
    this.observer = new ResizeObserver(() => this.resize());
    this.observer.observe(host);
    const loop = () => {
      this.frame = requestAnimationFrame(loop);
      this.controls.update();
      this.render();
    };
    loop();
  }

  setPoints(xyz: Float32Array, rgb: Uint8Array) {
    this.raw = { xyz, rgb };
    this.rebuildPoints();
  }

  setLook(look: Look) {
    this.look = look;
    this.rebuildPoints();
  }

  setGraph(nodes: NavNode[], edges: NavEdge[], show: boolean) {
    this.nodes = nodes;
    for (const o of this.graph) {
      this.scene.remove(o);
      if (o instanceof LineSegments2 || o instanceof THREE.Points)
        o.geometry.dispose();
    }
    this.graph = [];
    if (show) {
      const at = new Map(nodes.map((n) => [n.id, n]));
      const pts: number[] = [];
      for (const e of edges) {
        const a = at.get(e.u);
        const b = at.get(e.v);
        if (a && b)
          pts.push(
            a.xyz[0],
            a.xyz[1] + VIEW.graphLiftM,
            a.xyz[2],
            b.xyz[0],
            b.xyz[1] + VIEW.graphLiftM,
            b.xyz[2],
          );
      }
      if (pts.length) {
        const lines = new LineSegments2(
          new LineSegmentsGeometry().setPositions(pts),
          this.lineMaterial,
        );
        const dots = new THREE.BufferGeometry();
        dots.setAttribute(
          "position",
          new THREE.Float32BufferAttribute(
            nodes.flatMap((n) => [
              n.xyz[0],
              n.xyz[1] + VIEW.graphLiftM,
              n.xyz[2],
            ]),
            3,
          ),
        );
        const nodeDots = new THREE.Points(
          dots,
          new THREE.PointsMaterial({
            size: VIEW.nodePx,
            sizeAttenuation: false,
            depthTest: false,
            color: VIEW.graphColor,
            map: this.disc,
            alphaTest: 0.5,
          }),
        );
        lines.renderOrder = 1;
        nodeDots.renderOrder = 2;
        this.graph = [lines, nodeDots];
        for (const o of this.graph) this.scene.add(o);
      }
    }
    if (this.raw) this.rebuildPoints();
  }

  /** Saves the current view as a PNG with exportScale times the pixels. */
  saveImage(name: string) {
    const ratio = this.renderer.getPixelRatio();
    this.renderer.setPixelRatio(ratio * VIEW.exportScale);
    this.resize();
    this.render();
    const a = document.createElement("a");
    a.href = this.renderer.domElement.toDataURL("image/png");
    a.download = name;
    a.click();
    this.renderer.setPixelRatio(ratio);
    this.resize();
  }

  dispose() {
    cancelAnimationFrame(this.frame);
    this.observer.disconnect();
    this.controls.dispose();
    this.points?.geometry.dispose();
    for (const o of this.graph)
      if (o instanceof LineSegments2 || o instanceof THREE.Points)
        o.geometry.dispose();
    this.pointMaterial.dispose();
    this.lineMaterial.dispose();
    this.disc.dispose();
    this.edl.dispose();
    this.target.depthTexture?.dispose();
    this.target.dispose();
    this.renderer.dispose();
    this.host.removeChild(this.renderer.domElement);
  }

  private rebuildPoints() {
    if (!this.raw) return;
    const floorY = floorLevel(this.raw.xyz, this.nodes);
    const kept = cutAbove(this.raw.xyz, this.raw.rgb, floorY + this.look.cutM);
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(kept.xyz, 3));
    g.setAttribute(
      "color",
      new THREE.BufferAttribute(
        vertexColours(kept.xyz, kept.rgb, this.look.colouring, floorY),
        3,
      ),
    );
    if (this.points) {
      this.points.geometry.dispose();
      this.points.geometry = g;
    } else {
      this.points = new THREE.Points(g, this.pointMaterial);
      this.scene.add(this.points);
    }
    const shown = kept.xyz.length / 3;
    this.onShown(shown);
    if (!this.framed && shown) {
      // Frame the bulk of the points from above and to one side.
      const s = robustSphere(kept.xyz);
      const half = THREE.MathUtils.degToRad(VIEW.fovDeg / 2);
      const dist = (s.radius / Math.sin(half)) * VIEW.frameMargin;
      this.controls.target.copy(s.center);
      this.camera.position
        .copy(s.center)
        .add(
          new THREE.Vector3(...VIEW.viewFrom).normalize().multiplyScalar(dist),
        );
      this.controls.update();
      this.framed = true;
    }
  }

  private resize() {
    const w = Math.max(this.host.clientWidth, 1);
    const h = Math.max(this.host.clientHeight, 1);
    const r = this.renderer.getPixelRatio();
    this.minPx.value = VIEW.minPointPx * r;
    this.renderer.setSize(w, h);
    this.target.setSize(w * r, h * r);
    (this.edl.uniforms.texel.value as THREE.Vector2).set(
      1 / (w * r),
      1 / (h * r),
    );
    // Line widths are in CSS pixels, whatever the drawing buffer's size.
    this.lineMaterial.resolution.set(w, h);
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
  }

  private render() {
    if (!this.look.shading) {
      this.renderer.render(this.scene, this.camera);
      return;
    }
    this.renderer.setRenderTarget(this.target);
    this.renderer.render(this.scene, this.camera);
    this.renderer.setRenderTarget(null);
    this.renderer.render(this.post, this.postCamera);
  }
}
