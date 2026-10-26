import type {
  BuildingSummary,
  DraftChecks,
  DraftDiff,
  DraftInfo,
  FeedbackReport,
  FloorRaster,
  LoginResponse,
  Me,
  NavGraph,
  Proposal,
  SceneGraph,
  TextAnchorSet,
} from "./types";

const BASE = "/v1/studio";
const TOKEN_KEY = "beliefnav.studio.token";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

function token(): string | null {
  try {
    return sessionStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setToken(value: string | null): void {
  try {
    if (value) sessionStorage.setItem(TOKEN_KEY, value);
    else sessionStorage.removeItem(TOKEN_KEY);
  } catch {
    // Without session storage the user signs in again after a reload.
  }
}

async function call(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  const t = token();
  if (t) headers.set("Authorization", `Bearer ${t}`);
  if (init.body && !headers.has("Content-Type"))
    headers.set("Content-Type", "application/json");
  const r = await fetch(BASE + path, { ...init, headers });
  if (!r.ok) {
    let detail = r.statusText;
    try {
      detail = (await r.json()).detail ?? detail;
    } catch {
      // not JSON
    }
    throw new ApiError(
      r.status,
      typeof detail === "string" ? detail : JSON.stringify(detail),
    );
  }
  return r;
}

async function json<T>(path: string, init?: RequestInit): Promise<T> {
  return (await call(path, init)).json() as Promise<T>;
}

const body = (x: unknown) => JSON.stringify(x);

export const api = {
  login: (user: string, password: string) =>
    json<LoginResponse>("/login", {
      method: "POST",
      body: body({ user, password }),
    }),
  logout: () => call("/logout", { method: "POST" }),
  changePassword: (old: string, next: string) =>
    call("/password", { method: "POST", body: body({ old, new: next }) }),
  me: () => json<Me>("/me"),
  buildings: () => json<BuildingSummary[]>("/buildings"),
  drafts: (buildingId: string) =>
    json<DraftInfo[]>(`/drafts?building_id=${encodeURIComponent(buildingId)}`),
  newDraft: (buildingId: string) =>
    json<DraftInfo>(`/buildings/${buildingId}/drafts`, {
      method: "POST",
      body: "{}",
    }),
  navGraph: (id: string) => json<NavGraph>(`/drafts/${id}/nav_graph`),
  sceneGraph: (id: string) => json<SceneGraph>(`/drafts/${id}/scene_graph`),
  textAnchors: (id: string) =>
    json<TextAnchorSet>(`/drafts/${id}/text_anchors`),
  putNavGraph: (id: string, g: NavGraph) =>
    call(`/drafts/${id}/nav_graph`, { method: "PUT", body: body(g) }),
  putSceneGraph: (id: string, g: SceneGraph) =>
    call(`/drafts/${id}/scene_graph`, { method: "PUT", body: body(g) }),
  proposals: (id: string) => json<Proposal[]>(`/drafts/${id}/proposals/list`),
  decide: (
    id: string,
    pid: string,
    decision: "accept" | "reject" | "merge",
    name?: string,
    target?: string,
    affordances?: string[],
  ) =>
    json<Proposal>(`/drafts/${id}/proposals/${pid}`, {
      method: "POST",
      body: body({
        decision,
        name: name ?? null,
        target: target ?? null,
        affordances: affordances ?? null,
      }),
    }),
  cropUrl: (id: string, pid: string) =>
    `${BASE}/drafts/${id}/proposals/${pid}/crop.jpg`,
  importTimetables: (id: string, csv: string) =>
    json<{ rooms: number; slots: number; unmatched: string[] }>(
      `/drafts/${id}/timetables/import`,
      { method: "POST", body: body({ csv }) },
    ),
  diff: (id: string) => json<DraftDiff>(`/drafts/${id}/diff/summary`),
  qa: (id: string) => json<DraftChecks>(`/drafts/${id}/qa/checks`),
  publish: (id: string) =>
    json<DraftInfo>(`/drafts/${id}/publish`, { method: "POST" }),
  feedback: (buildingId: string, version?: string) =>
    json<FeedbackReport>(
      `/buildings/${buildingId}/feedback` +
        (version ? `?map_version=${encodeURIComponent(version)}` : ""),
    ),
  setCurrent: (buildingId: string, version: string) =>
    call(`/buildings/${buildingId}/current`, {
      method: "POST",
      body: body({ map_version: version }),
    }),
  async floorRaster(
    id: string,
    floor: number,
  ): Promise<{ url: string; raster: FloorRaster }> {
    const r = await call(`/drafts/${id}/floors/${floor}.png`);
    const raster = JSON.parse(
      r.headers.get("X-Floor-Raster") ?? "{}",
    ) as FloorRaster;
    return { url: URL.createObjectURL(await r.blob()), raster };
  },
  async points(
    id: string,
    floor: number,
  ): Promise<{ xyz: Float32Array; rgb: Uint8Array }> {
    const buf = await (
      await call(`/drafts/${id}/points/${floor}`)
    ).arrayBuffer();
    const n = buf.byteLength / 15;
    return {
      xyz: new Float32Array(buf, 0, n * 3),
      rgb: new Uint8Array(buf, n * 12, n * 3),
    };
  },
  /** An image the browser loads with the sign-in header (crops). */
  async blobUrl(url: string): Promise<string> {
    const headers = new Headers();
    const t = token();
    if (t) headers.set("Authorization", `Bearer ${t}`);
    const r = await fetch(url, { headers });
    if (!r.ok) throw new ApiError(r.status, r.statusText);
    return URL.createObjectURL(await r.blob());
  },
};
