// Types of the Map Studio API (server/api/src/beliefnav_api/studio/routes.py)
// and of the map products it edits (schemas/map). A test checks the field
// names against schemas/api/v1/openapi.json.

export type Role = "admin" | "mapmaker" | "reviewer";

export interface LoginResponse {
  token: string;
  user: string;
  role: Role;
  must_change: boolean;
}

export interface Me {
  user: string;
  role: Role;
  must_change: boolean;
  can: string[];
}

export interface VersionInfo {
  map_version: string;
  created_at: string;
  floors: number[];
  current: boolean;
  bundle_bytes: number;
  bundle_sha256: string;
  published_by?: string | null;
  draft?: string | null;
}

export interface DraftChecks {
  floors: Record<string, { nodes: number; pieces: number[] }>;
  stairs_edges: number;
}

export interface BuildingSummary {
  building_id: string;
  current: string | null;
  versions: VersionInfo[];
}

export interface DraftInfo {
  id: string;
  building_id: string;
  base_version: string;
  created_by: string;
  created_at: string;
  updated_at: string;
  status: "open" | "published" | "discarded";
  edits: number;
  published_version: string | null;
}

export type NavNodeKind =
  "CORRIDOR" | "JUNCTION" | "DOOR" | "POI" | "STAIRS" | "LIFT" | "ENTRANCE";
export type EdgeKind = "WALK" | "STAIRS" | "LIFT" | "RAMP";

export interface NavNode {
  id: string;
  floor: number;
  xyz: [number, number, number];
  kind: NavNodeKind;
  scene_node?: string | null;
}

export interface NavEdge {
  id: string;
  u: string;
  v: string;
  length_m: number;
  bidirectional: boolean;
  accessible: boolean;
  width_m: number;
  floor_change: number;
  kind: EdgeKind;
  L_mean: number;
}

export interface NavGraph {
  schema_version: string;
  building_id: string;
  map_version: string;
  floors: number[];
  nodes: NavNode[];
  edges: NavEdge[];
}

export interface OpeningHours {
  days: number[];
  open: string;
  close: string;
}

export interface Knowledge {
  hours?: OpeningHours[] | null;
  timetable_id?: string | null;
  services?: string[];
  access?: "PUBLIC" | "STAFF" | "RESTRICTED";
  availability_prior?: number | null;
}

export type SceneKind = "FLOOR" | "AREA" | "ROOM" | "OBJECT" | "POI";

export interface SceneNode {
  id: string;
  kind: SceneKind;
  parent?: string | null;
  floor: number;
  xyz: [number, number, number];
  extent?: [number, number, number] | null;
  nav_node: string;
  label: string;
  aliases?: string[];
  caption?: string;
  affordances?: string[];
  text_anchor_ids?: string[];
  knowledge?: Knowledge;
  verified?: boolean;
  verified_by?: string | null;
  updated_at: string;
  [extra: string]: unknown;
}

export interface SceneGraph {
  schema_version: string;
  building_id: string;
  map_version: string;
  nodes: SceneNode[];
}

export interface TextAnchor {
  id: string;
  text_raw: string;
  text_norm: string;
  kind: "ROOM_CODE" | "NAME" | "GENERIC";
  floor: number;
  xyz: [number, number, number];
  normal: [number, number, number];
  n_obs: number;
  legibility_m: number;
  char_height_m: number;
  ocr_conf: number;
}

export interface TextAnchorSet {
  schema_version: string;
  building_id: string;
  map_version: string;
  anchors: TextAnchor[];
}

export interface Proposal {
  id: string;
  label: string;
  floor: number;
  xyz: [number, number, number];
  n_views: number;
  score_max: number;
  score_mean: number;
  status: "proposed" | "accepted" | "rejected" | "merged";
  merged_into?: string;
  scene_node?: string;
  decided_by?: string;
  /** S12.1: the model's caption, whether it agrees with the detector's
   * label, and suggested affordances. */
  caption?: string;
  shows?: boolean;
  affordances?: string[];
}

export interface FloorRaster {
  floor: number;
  width_px: number;
  height_px: number;
  metres_per_px: number;
  origin_x_m: number;
  origin_z_m: number;
  floor_y_m: number;
}

export interface ItemDiff {
  added: string[];
  removed: string[];
  changed: string[];
}

export type DraftDiff = Record<string, Record<string, ItemDiff>>;

/** S14.8 (D-0221): what visitors reported for one map version. */
export interface PlaceFlag {
  place: string;
  name: string;
  floor?: number | null;
  works: number;
  does_not_work: number;
  flagged: boolean;
  last_day: string;
}

export interface AreaFlag {
  area: string;
  name: string;
  floor?: number | null;
  queries: number;
  failures: number;
  flagged: boolean;
}

export interface SurveyAnswer {
  day: string;
  place?: string | null;
  place_name?: string | null;
  ease_rating?: number | null;
  directions_rating?: number | null;
  changes: BuildingChange[];
  suggestion?: string | null;
}

/** Answers to "Was anything different from the app?". */
export type BuildingChange =
  "PLACE_MOVED_OR_CLOSED" | "PATH_BLOCKED" | "NAME_OR_SIGN_WRONG";

export interface FeedbackReport {
  building_id: string;
  map_version: string;
  versions: string[];
  retention_days: number;
  since: string;
  places: PlaceFlag[];
  areas: AreaFlag[];
  survey: {
    answers: number;
    ease_rating_mean?: number | null;
    directions_rating_mean?: number | null;
    ease_ratings: number[];
    directions_ratings: number[];
    changes: Record<BuildingChange, number>;
    unchanged: number;
  };
  reports: SurveyAnswer[];
}
