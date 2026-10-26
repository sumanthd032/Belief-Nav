"""Map Studio API under ``/v1/studio`` (S8.1; ``ARCHITECTURE.md §4.3``).

Studio routes use Studio sign-in (``Authorization: Bearer <token>``), not
the device keys of the phone routes. An account still on its one-time
password may only change it.
"""

from __future__ import annotations

import io
import json
import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any

import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from beliefnav_api.feedback import FeedbackReport, FeedbackStore
from beliefnav_api.studio.accounts import CAN, AccountStore, LoginGuard, Role, Session
from beliefnav_api.studio.drafts import PRODUCT_MODELS, CalibratorsMissing, DraftStore
from beliefnav_core import mapstore
from beliefnav_core import points as point_filter
from beliefnav_core.config import PublishConfig, StudioConfig
from beliefnav_core.mapstore import MapStore

PREFIX = "/v1/studio"
BEARER = HTTPBearer(auto_error=False)
MAX_POINTS_PER_FLOOR = 150_000


@dataclass
class Studio:
    accounts: AccountStore
    drafts: DraftStore
    maps: MapStore
    config: StudioConfig = field(default_factory=StudioConfig)
    guard: LoginGuard | None = None
    feedback: FeedbackStore | None = None

    def __post_init__(self):
        if self.guard is None:
            self.guard = LoginGuard(self.config)


log = logging.getLogger("beliefnav.studio")


def client_host(request: Request) -> str:
    return request.client.host if request.client else ""


def local_only(st: Studio, role: Role, host: str) -> bool:
    """Whether this role may not work from this client address (D-0163)."""
    return role.value in st.config.local_only_roles and host not in (
        st.config.local_hosts
    )


LOCAL_ONLY = (
    "admin and mapmaker accounts sign in only on the server itself"
    " (Chrome Remote Desktop, https://127.0.0.1:8443/studio/)"
)


class LoginRequest(BaseModel):
    user: str
    password: str


class LoginResponse(BaseModel):
    token: str
    user: str
    role: Role
    must_change: bool


class PasswordRequest(BaseModel):
    old: str
    new: str


class Me(BaseModel):
    user: str
    role: Role
    must_change: bool
    can: list[str]


class VersionInfo(BaseModel):
    map_version: str
    created_at: str
    floors: list[int]
    current: bool
    bundle_bytes: int
    bundle_sha256: str
    published_by: str | None = Field(None, description="none for a pipeline run")
    draft: str | None = None


class BuildingSummary(BaseModel):
    building_id: str
    current: str | None
    versions: list[VersionInfo]


class DraftInfo(BaseModel):
    id: str
    building_id: str
    base_version: str
    created_by: str
    created_at: str
    updated_at: str
    status: str
    edits: int = 0
    published_version: str | None = None


class NewDraft(BaseModel):
    base_version: str | None = Field(None, description="default: the current version")


class Decision(BaseModel):
    decision: str = Field(pattern="^(accept|reject|merge)$")
    name: str | None = None
    target: str | None = Field(
        None, description="the place a merged proposal duplicates"
    )
    affordances: list[str] | None = Field(
        None, description="kept on an accepted place; default: the suggested ones"
    )


class CurrentRequest(BaseModel):
    map_version: str


def studio_of(request: Request) -> Studio:
    st = getattr(request.app.state, "studio", None)
    if st is None:
        raise HTTPException(503, "Map Studio is not configured")
    return st


def signed_in(
    request: Request,
    cred: Annotated[HTTPAuthorizationCredentials | None, Depends(BEARER)],
) -> Session:
    st = studio_of(request)
    s = st.accounts.session(cred.credentials if cred else None)
    if s is None:
        raise HTTPException(401, "sign in first")
    if local_only(st, s.role, client_host(request)):
        raise HTTPException(403, LOCAL_ONLY)
    return s


def active(request: Request, s: Annotated[Session, Depends(signed_in)]) -> Session:
    if studio_of(request).accounts.must_change(s.user):
        raise HTTPException(403, "change your one-time password first")
    return s


def allowed(s: Session, what: str) -> None:
    if s.role not in CAN[what]:
        raise HTTPException(
            403, f"the {s.role.value} role may not {what.replace('_', ' ')}"
        )


def _draft_info(meta: dict) -> DraftInfo:
    return DraftInfo(**{k: v for k, v in meta.items() if k in DraftInfo.model_fields})


def _draft(st: Studio, draft_id: str) -> dict:
    try:
        return st.drafts.meta(draft_id)
    except KeyError:
        raise HTTPException(404, f"no draft {draft_id}") from None


router = APIRouter(prefix=PREFIX, tags=["studio"])
Active = Annotated[Session, Depends(active)]


@router.post("/login", response_model=LoginResponse)
def login(req: LoginRequest, request: Request):
    st = studio_of(request)
    host = client_host(request)
    # An editing role from the Wi-Fi is refused before the password is
    # checked, with one answer whatever the password, and counted against
    # the address only: guesses there neither probe the password nor lock
    # the account on the server itself (D-0171). Names compare as the account
    # store does, so "ADA" is the admin "ada" here too (D-0172).
    name = st.accounts.name_of(req.user)
    account = st.accounts.users().get(name) if name is not None else None
    remote_editor = account is not None and local_only(st, Role(account["role"]), host)
    wait = st.guard.blocked_for(None if remote_editor else req.user, host)
    if wait > 0:
        log.warning("Studio sign-in refused for %r from %s: locked", req.user, host)
        raise HTTPException(
            429,
            f"too many failed sign-ins; try again in {int(wait // 60) + 1} min",
            headers={"Retry-After": str(int(wait) + 1)},
        )
    if remote_editor:
        st.guard.failed(None, host)
        log.warning("Studio sign-in for %r from %s refused: not local", req.user, host)
        raise HTTPException(403, LOCAL_ONLY)
    got = st.accounts.sign_in(req.user, req.password)
    if got is None:
        st.guard.failed(req.user, host)
        log.warning("failed Studio sign-in for %r from %s", req.user, host)
        raise HTTPException(401, "wrong user name or password")
    token, s = got
    st.guard.succeeded(req.user)
    return LoginResponse(
        token=token,
        user=s.user,
        role=s.role,
        must_change=st.accounts.must_change(s.user),
    )


@router.post("/logout", status_code=204)
def logout(
    request: Request,
    cred: Annotated[HTTPAuthorizationCredentials | None, Depends(BEARER)],
):
    if cred:
        studio_of(request).accounts.sign_out(cred.credentials)
    return Response(status_code=204)


@router.post("/password", status_code=204)
def password(
    req: PasswordRequest, request: Request, s: Annotated[Session, Depends(signed_in)]
):
    try:
        studio_of(request).accounts.change_password(s.user, req.old, req.new)
    except PermissionError as e:
        raise HTTPException(403, str(e)) from None
    except ValueError as e:
        raise HTTPException(422, str(e)) from None
    return Response(status_code=204)


@router.get("/me", response_model=Me)
def me(request: Request, s: Annotated[Session, Depends(signed_in)]):
    st = studio_of(request)
    return Me(
        user=s.user,
        role=s.role,
        must_change=st.accounts.must_change(s.user),
        can=sorted(k for k, roles in CAN.items() if s.role in roles),
    )


@router.get("/buildings", response_model=list[BuildingSummary])
def buildings(request: Request, s: Active):
    st = studio_of(request)
    out = []
    for b in st.maps.buildings():
        cur = st.maps.current(b)
        vs = []
        for v in st.maps.versions(b):
            man = st.maps.manifest(b, v)
            data = st.maps.bundle_path(b, v).read_bytes()
            sp = st.maps.version_dir(b, v) / "studio.json"
            studio = json.loads(sp.read_text()) if sp.exists() else {}
            vs.append(
                VersionInfo(
                    map_version=v,
                    created_at=man.created_at.isoformat(),
                    floors=man.floors,
                    current=v == cur,
                    bundle_bytes=len(data),
                    bundle_sha256=mapstore.sha256(data),
                    published_by=studio.get("published_by"),
                    draft=studio.get("draft"),
                )
            )
        out.append(BuildingSummary(building_id=b, current=cur, versions=vs))
    return out


@router.post("/buildings/{building_id}/current", status_code=204)
def set_current(building_id: str, req: CurrentRequest, request: Request, s: Active):
    """Roll back (or forward) to a published version."""
    allowed(s, "publish")
    try:
        studio_of(request).drafts.roll_to(building_id, req.map_version, s.user)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e)) from None
    except CalibratorsMissing as e:
        raise HTTPException(409, str(e)) from None
    return Response(status_code=204)


@router.get("/buildings/{building_id}/feedback", response_model=FeedbackReport)
def feedback(
    building_id: str,
    request: Request,
    s: Active,
    map_version: str | None = None,
):
    """Change flags, ratings and suggestions of one map version, by default
    the current one (S14.8, D-0221)."""
    allowed(s, "read_feedback")
    st = studio_of(request)
    if st.feedback is None:
        raise HTTPException(503, "feedback is not configured")
    if building_id not in st.maps.buildings():
        raise HTTPException(404, f"no building {building_id}")
    if map_version is not None and map_version not in st.maps.versions(building_id):
        raise HTTPException(404, f"no version {map_version}")
    return st.feedback.report(
        st.maps, building_id, map_version, datetime.now(UTC).date()
    )


@router.get("/buildings/{building_id}/versions/{version}/qa")
def version_qa(building_id: str, version: str, request: Request, s: Active):
    st = studio_of(request)
    if version not in st.maps.versions(building_id):
        raise HTTPException(404, f"no version {version}")
    p = st.maps.version_dir(building_id, version) / "qa.json"
    return JSONResponse(json.loads(p.read_text()) if p.exists() else {})


@router.get("/drafts", response_model=list[DraftInfo])
def drafts(request: Request, s: Active, building_id: str | None = None):
    return [_draft_info(d) for d in studio_of(request).drafts.list(building_id)]


@router.post(
    "/buildings/{building_id}/drafts", response_model=DraftInfo, status_code=201
)
def new_draft(building_id: str, req: NewDraft, request: Request, s: Active):
    allowed(s, "create_draft")
    try:
        meta = studio_of(request).drafts.create(building_id, req.base_version, s.user)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e)) from None
    return _draft_info(meta)


@router.get("/drafts/{draft_id}", response_model=DraftInfo)
def draft(draft_id: str, request: Request, s: Active):
    return _draft_info(_draft(studio_of(request), draft_id))


@router.get("/drafts/{draft_id}/edits")
def draft_edits(draft_id: str, request: Request, s: Active):
    st = studio_of(request)
    _draft(st, draft_id)
    return JSONResponse(st.drafts.edits(draft_id))


@router.get("/drafts/{draft_id}/{product}")
def get_product(draft_id: str, product: str, request: Request, s: Active):
    st = studio_of(request)
    _draft(st, draft_id)
    if product not in PRODUCT_MODELS:
        raise HTTPException(404, f"no product {product}")
    return JSONResponse(st.drafts.product(draft_id, product).to_json_dict())


@router.put("/drafts/{draft_id}/{product}", status_code=204)
def put_product(
    draft_id: str, product: str, doc: dict[str, Any], request: Request, s: Active
):
    allowed(s, "edit_graph" if product == "nav_graph" else "edit_places")
    st = studio_of(request)
    _draft(st, draft_id)
    if product not in PRODUCT_MODELS:
        raise HTTPException(404, f"no product {product}")
    if product == "scene_graph" and s.role == Role.REVIEWER:
        _reviewer_may(st.drafts.product(draft_id, "scene_graph"), doc)
    try:
        st.drafts.put_product(draft_id, product, doc, s.user)
    except PermissionError as e:
        raise HTTPException(409, str(e)) from None
    except ValueError as e:
        raise HTTPException(422, str(e)[:2000]) from None
    return Response(status_code=204)


def _reviewer_may(before, doc: dict) -> None:
    """A reviewer edits names, aliases, knowledge and visibility, not
    positions, kinds or graph attachments, and adds or removes nothing."""
    keep = ("id", "kind", "floor", "xyz", "nav_node", "parent")
    old = {n.id: n.model_dump(mode="json") for n in before.nodes}
    new = {n["id"]: n for n in doc.get("nodes", [])}
    if set(old) != set(new):
        raise HTTPException(403, "a reviewer may not add or remove places")
    for k, n in new.items():
        if any(n.get(f) != old[k].get(f) for f in keep):
            raise HTTPException(403, f"a reviewer may not move or re-attach {k}")


@router.get("/drafts/{draft_id}/proposals/list")
def proposals(draft_id: str, request: Request, s: Active):
    st = studio_of(request)
    _draft(st, draft_id)
    return JSONResponse(st.drafts.proposals(draft_id))


@router.post("/drafts/{draft_id}/proposals/{proposal_id}")
def decide(draft_id: str, proposal_id: str, req: Decision, request: Request, s: Active):
    allowed(s, "edit_places")
    st = studio_of(request)
    _draft(st, draft_id)
    try:
        return JSONResponse(
            st.drafts.decide(
                draft_id,
                proposal_id,
                req.decision,
                s.user,
                req.name,
                req.target,
                req.affordances,
            )
        )
    except KeyError:
        raise HTTPException(404, f"no proposal {proposal_id}") from None
    except PermissionError as e:
        raise HTTPException(409, str(e)) from None
    except ValueError as e:
        raise HTTPException(422, str(e)) from None


@router.get(
    "/drafts/{draft_id}/proposals/{proposal_id}/crop.jpg",
    response_class=Response,
    responses={200: {"content": {"image/jpeg": {}}}},
)
def crop(draft_id: str, proposal_id: str, request: Request, s: Active):
    """The proposal's best view, cropped around its box."""
    from PIL import Image

    st = studio_of(request)
    meta = _draft(st, draft_id)
    p = next((x for x in st.drafts.proposals(draft_id) if x["id"] == proposal_id), None)
    if p is None:
        raise HTTPException(404, f"no proposal {proposal_id}")
    img = Path(p["best_view"]["image"])
    run = meta.get("run_dir")
    # Only keyframe images of the draft's own mapping run are served.
    if not run or Path(run).resolve() not in img.resolve().parents:
        raise HTTPException(404, "the image is not part of the draft's run")
    x0, y0, x1, y1 = p["best_view"]["box"]
    pad = 0.25 * max(x1 - x0, y1 - y0)
    with Image.open(img) as im:
        c = im.crop((max(0, x0 - pad), max(0, y0 - pad), x1 + pad, y1 + pad))
        c.thumbnail((480, 480))
        buf = io.BytesIO()
        c.convert("RGB").save(buf, format="JPEG", quality=85)
    return Response(buf.getvalue(), media_type="image/jpeg")


class TimetableCsv(BaseModel):
    csv: str = Field(description="columns room, day, start, end, label")


@router.get("/drafts/{draft_id}/timetables/list")
def timetables(draft_id: str, request: Request, s: Active):
    st = studio_of(request)
    _draft(st, draft_id)
    return JSONResponse(
        [t.model_dump(mode="json") for t in st.drafts.timetables(draft_id)]
    )


@router.post("/drafts/{draft_id}/timetables/import")
def import_timetables(draft_id: str, req: TimetableCsv, request: Request, s: Active):
    allowed(s, "edit_places")
    st = studio_of(request)
    _draft(st, draft_id)
    try:
        return JSONResponse(st.drafts.import_timetables(draft_id, req.csv, s.user))
    except PermissionError as e:
        raise HTTPException(409, str(e)) from None
    except ValueError as e:
        raise HTTPException(422, str(e)) from None


@router.get("/drafts/{draft_id}/diff/summary")
def diff(draft_id: str, request: Request, s: Active):
    st = studio_of(request)
    _draft(st, draft_id)
    return JSONResponse(st.drafts.diff(draft_id))


@router.get("/drafts/{draft_id}/qa/checks")
def draft_qa(draft_id: str, request: Request, s: Active):
    """Checks on the draft graph: connected pieces per floor, places on
    graph nodes, stairs per floor pair."""
    import networkx as nx

    st = studio_of(request)
    _draft(st, draft_id)
    nav = st.drafts.product(draft_id, "nav_graph")
    floors = {}
    for f in nav.floors:
        g = nx.Graph()
        ids = [n.id for n in nav.nodes if n.floor == f]
        g.add_nodes_from(ids)
        g.add_edges_from(
            (e.u, e.v)
            for e in nav.edges
            if e.floor_change == 0 and e.u in g and e.v in g
        )
        parts = sorted((len(c) for c in nx.connected_components(g)), reverse=True)
        floors[str(f)] = {"nodes": len(ids), "pieces": parts}
    stairs = sum(1 for e in nav.edges if e.kind.value == "STAIRS")
    return JSONResponse({"floors": floors, "stairs_edges": stairs})


@router.get("/drafts/{draft_id}/floors/{floor}.png", response_class=Response)
def floor_png(draft_id: str, floor: int, request: Request, s: Active):
    st = studio_of(request)
    meta = _draft(st, draft_id)
    from beliefnav_core.mapstore import unzip_bundle

    files = unzip_bundle(
        st.maps.bundle_path(meta["building_id"], meta["base_version"]).read_bytes()
    )
    key = f"floors/{floor}.png"
    if key not in files:
        raise HTTPException(404, f"no raster of floor {floor}")
    raster = json.loads(files[f"floors/{floor}.json"])
    return Response(
        files[key],
        media_type="image/png",
        headers={"X-Floor-Raster": json.dumps(raster)},
    )


_POINTS: dict[tuple[str, str, int], bytes] = {}


@router.get("/drafts/{draft_id}/points/{floor}", response_class=Response)
def points(draft_id: str, floor: int, request: Request, s: Active):
    """The base version's 3D points of one floor in M, thinned, as float32
    x, y, z then uint8 r, g, b per point (little endian)."""
    st = studio_of(request)
    meta = _draft(st, draft_id)
    key = (meta["building_id"], meta["base_version"], floor)
    if key not in _POINTS:
        try:
            import pycolmap
        except ImportError:
            raise HTTPException(
                503, "the 3D view needs pycolmap on the server"
            ) from None
        vdir = st.maps.version_dir(meta["building_id"], meta["base_version"])
        levels = json.loads((vdir / "frame.json").read_text()).get("floor_y_m", {})
        if str(floor) not in levels:
            raise HTTPException(404, f"no floor {floor}")
        rec = pycolmap.Reconstruction(str(vdir / "sfm"))
        pts = list(rec.points3D.values())
        xyz = np.array([p.xyz for p in pts], dtype=np.float32).reshape(-1, 3)
        rgb = np.array([p.color for p in pts], dtype=np.uint8).reshape(-1, 3)
        track = np.array([p.track.length() for p in pts])
        error = np.array([p.error for p in pts])
        cams = np.array(
            [rec.image(i).projection_center() for i in rec.reg_image_ids()]
        ).reshape(-1, 3)
        y0 = levels[str(floor)]
        keep = (xyz[:, 1] > y0 - 0.5) & (xyz[:, 1] < y0 + 3.0)
        keep &= point_filter.keep_mask(xyz, cams, track, error, PublishConfig())
        xyz, rgb = xyz[keep], rgb[keep]
        if len(xyz) > MAX_POINTS_PER_FLOOR:
            idx = np.random.default_rng(0).choice(
                len(xyz), MAX_POINTS_PER_FLOOR, replace=False
            )
            xyz, rgb = xyz[idx], rgb[idx]
        _POINTS[key] = xyz.astype("<f4").tobytes() + rgb.tobytes()
    data = _POINTS[key]
    return Response(
        data,
        media_type="application/octet-stream",
        headers={"X-Points": str(len(data) // 15)},
    )


@router.post("/drafts/{draft_id}/publish", response_model=DraftInfo)
def publish(draft_id: str, request: Request, s: Active):
    allowed(s, "publish")
    st = studio_of(request)
    _draft(st, draft_id)
    try:
        st.drafts.publish(draft_id, s.user)
    except (PermissionError, CalibratorsMissing) as e:
        raise HTTPException(409, str(e)) from None
    return _draft_info(st.drafts.meta(draft_id))
