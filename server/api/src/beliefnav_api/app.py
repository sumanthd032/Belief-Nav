"""FastAPI application: ``/v1/need``, ``/v1/verify``, ``/v1/feedback``,
``/v1/buildings`` and ``/healthz``.

The services are attached to ``app.state`` after creation, so the OpenAPI
document can be generated without loading any model. Query images are read
into memory for the request only and never written anywhere (PRIVACY.md):
Starlette spools uploaded files above ``spool_max_size`` to a temporary file
on disk, so that limit is raised to the request cap of ``ApiConfig`` and
larger requests are refused before they are read.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated

from fastapi import FastAPI, File, Form, Request, Security, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.security import APIKeyHeader
from pydantic import ValidationError
from starlette.formparsers import MultiPartParser

from beliefnav_api.feedback import FeedbackStore
from beliefnav_api.keys import HEADER, KeyStore
from beliefnav_api.localize.routes import LOCALIZE_PATH
from beliefnav_api.localize.routes import router as localize_router
from beliefnav_api.studio.routes import router as studio_router
from beliefnav_api.tunnel import TunnelAddress, via_tunnel
from beliefnav_core.config import ApiConfig, TunnelConfig
from beliefnav_core.mapstore import MapStore
from beliefnav_core.schemas import SCHEMA_VERSION, api
from beliefnav_core.schemas.common import Schema
from beliefnav_need.model import PromptTemplate
from beliefnav_need.service import NeedService, RequestError, StubVerifier

SERVER_VERSION = "0.1.0"
JPEG_MAGIC = b"\xff\xd8"
CONFLICT = {409: {"model": api.MapVersionConflict}}
UPLOAD_LIMITS = {
    411: {"description": "The request has no Content-Length header"},
    413: {"description": "The request is larger than the upload cap"},
}
VERIFY_PATH = "/v1/verify"
# Reachable without a key, so a client can check the server and the map version
# before it has one (docs/06 §2.7).
OPEN_PATHS = frozenset({"/healthz"})
# Map Studio has its own sign-in (accounts and roles, D-0133) and its web app.
STUDIO_PREFIXES = ("/v1/studio", "/studio")
UNAUTHORIZED = {401: {"description": "No valid X-API-Key header"}}
# Documents the header in OpenAPI; the middleware enforces it before the body
# of a request is read.
API_KEY = Security(APIKeyHeader(name=HEADER, auto_error=False))


def _json(model: Schema, status: int = 200) -> JSONResponse:
    return JSONResponse(model.to_json_dict(), status_code=status)


def _conflict(current: str) -> JSONResponse:
    return _json(api.MapVersionConflict(current_map_version=current), 409)


def _error(status: int, detail: str) -> JSONResponse:
    return JSONResponse({"detail": detail}, status_code=status)


def create_app(
    clock: Callable[[], datetime] | None = None,
    cfg: ApiConfig | None = None,
    keys: KeyStore | None = None,
    tunnel: TunnelConfig | None = None,
) -> FastAPI:
    now = clock or (lambda: datetime.now(UTC))
    limits = cfg or ApiConfig()
    tunnel_cfg = tunnel or TunnelConfig()
    # Class-wide in Starlette; only ever raised, so every accepted upload of
    # every app in this process stays in memory.
    MultiPartParser.spool_max_size = max(
        MultiPartParser.spool_max_size, limits.max_upload_bytes
    )
    app = FastAPI(
        title="BeliefNav server",
        version=SERVER_VERSION,
        description=f"Contracts {SCHEMA_VERSION}; see docs/06 §2.",
    )

    def need_service(request: Request) -> NeedService | None:
        return getattr(request.app.state, "need", None)

    def map_store(request: Request) -> MapStore | None:
        return getattr(request.app.state, "maps", None)

    def feedback_store(request: Request) -> FeedbackStore | None:
        return getattr(request.app.state, "feedback", None)

    def tunnel_url(request: Request) -> str | None:
        address: TunnelAddress | None = getattr(request.app.state, "tunnel", None)
        return address.current() if address is not None else None

    @app.middleware("http")
    async def guard(request: Request, call_next):
        # Every route but /healthz needs a live per-device key (D-0089). The
        # same answer for a missing, wrong or revoked key tells a caller nothing.
        studio = request.url.path.startswith(STUDIO_PREFIXES)
        # The tunnel carries the phone API only; Studio stays on the campus
        # Wi-Fi and the server itself (team, D-0227).
        if studio and via_tunnel(request, tunnel_cfg):
            return _error(403, "Map Studio is not served through the tunnel")
        if request.url.path not in OPEN_PATHS and not studio:
            if keys is None:
                return _error(503, "API keys are not configured")
            if keys.check(request.headers.get(HEADER)) is None:
                return _error(401, "a valid X-API-Key header is required")
        # Checked before the body is read, so an oversized image is never
        # spooled. Without a length the size is unknown until read: refuse.
        if request.method == "POST" and request.url.path in (
            VERIFY_PATH,
            LOCALIZE_PATH,
        ):
            length = request.headers.get("content-length", "")
            if not length.isdigit():
                return _error(411, "a Content-Length header is required")
            if int(length) > limits.max_upload_bytes:
                return _error(
                    413, f"the request exceeds {limits.max_upload_bytes} bytes"
                )
        return await call_next(request)

    @app.get("/healthz", response_model=api.HealthResponse)
    def healthz(request: Request) -> JSONResponse:
        loc = getattr(request.app.state, "localize", None)
        localization = loc.status() if loc is not None else []
        # An uncalibrated current map is refused or uncalibrated: DEGRADED.
        loc_ok = all(e.calibrated for e in localization if e.current)
        svc = need_service(request)
        if svc is None:
            return _json(
                api.HealthResponse(
                    status=api.HealthStatus.DEGRADED,
                    server_version=SERVER_VERSION,
                    map_versions={},
                    localization=localization,
                    tunnel_url=tunnel_url(request),
                )
            )
        hashes = {"need_model": svc.pipe.model.name}
        for name in ("score", "expand"):
            t = PromptTemplate.load(name, svc.pipe.model.template_version)
            hashes[f"prompt_{name}_{t.version}"] = t.sha256
        return _json(
            api.HealthResponse(
                status=api.HealthStatus.OK if loc_ok else api.HealthStatus.DEGRADED,
                server_version=SERVER_VERSION,
                map_versions={svc.nav.building_id: svc.map_version},
                model_hashes=hashes,
                localization=localization,
                tunnel_url=tunnel_url(request),
            )
        )

    @app.post(
        "/v1/need",
        response_model=api.NeedResponse,
        responses={**CONFLICT, **UNAUTHORIZED},
        dependencies=[API_KEY],
    )
    def need(req: api.NeedRequest, request: Request) -> JSONResponse:
        svc = need_service(request)
        if svc is None:
            return _error(503, "the need service is not loaded")
        if req.map_version != svc.map_version:
            return _conflict(svc.map_version)
        try:
            return _json(svc.handle(req))
        except RequestError as e:
            return _error(422, str(e))

    @app.post(
        VERIFY_PATH,
        response_model=api.VerifyResponse,
        responses={**CONFLICT, **UPLOAD_LIMITS, **UNAUTHORIZED},
        dependencies=[API_KEY],
    )
    async def verify(
        request: Request,
        meta: Annotated[str, Form(description="VerifyMeta as JSON")],
        image: Annotated[UploadFile, File(description="JPEG frame")],
    ) -> JSONResponse:
        svc = need_service(request)
        verifier: StubVerifier | None = getattr(request.app.state, "verifier", None)
        if svc is None or verifier is None:
            return _error(503, "the verification service is not loaded")
        try:
            m = api.VerifyMeta.model_validate_json(meta)
        except ValidationError as e:
            return _error(422, e.errors(include_url=False)[0]["msg"])
        if m.map_version != svc.map_version:
            return _conflict(svc.map_version)
        frame = await image.read()
        if not frame.startswith(JPEG_MAGIC):
            return _error(422, "the image must be a JPEG")
        return _json(verifier.handle(m, svc.pipe, now(), frame=frame))

    @app.post(
        "/v1/feedback",
        status_code=204,
        responses={
            404: {"description": "Unknown map version"},
            **CONFLICT,
            **UNAUTHORIZED,
        },
    )
    def feedback(req: api.FeedbackRequest, request: Request) -> Response:
        """An arrival answer or a survey (S14.8, D-0221), kept for the change
        flags in Map Studio without the device or its key."""
        store, fb = map_store(request), feedback_store(request)
        if store is None or fb is None:
            return _error(503, "feedback is not configured")
        building = next(
            (b for b in store.buildings() if req.map_version in store.versions(b)),
            None,
        )
        if building is None:
            return _error(404, f"no map version {req.map_version}")
        current = store.current(building)
        if current != req.map_version:
            return _conflict(current)
        fb.add(building, req, now().date())
        return Response(status_code=204)

    @app.get(
        "/v1/codes/{code}",
        response_model=api.LocationCode,
        responses={404: {"description": "Unknown or retired code"}, **UNAUTHORIZED},
    )
    def location_code(code: str, request: Request, key: str | None = API_KEY):
        store = map_store(request)
        if store is None:
            return _error(503, "the map store is not configured")
        found = store.resolve(code)
        if found is None:
            return _error(404, f"no building has the code {code}")
        return _json(found)

    @app.get(
        "/v1/buildings/{building_id}",
        response_model=api.BuildingInfo,
        responses={404: {"description": "No map of this building"}, **UNAUTHORIZED},
    )
    def building(building_id: str, request: Request, key: str | None = API_KEY):
        store = map_store(request)
        if store is None:
            return _error(503, "the map store is not configured")
        info = store.info(building_id)
        if info is None:
            return _error(404, f"no map of building {building_id}")
        return _json(info)

    @app.get(
        "/v1/buildings/{building_id}/bundle",
        response_class=FileResponse,
        responses={
            200: {"content": {"application/zip": {}}, "description": "The bundle"},
            404: {"description": "No map of this building"},
            **CONFLICT,
            **UNAUTHORIZED,
        },
    )
    def bundle(
        building_id: str,
        request: Request,
        map_version: str | None = None,
        key: str | None = API_KEY,
    ):
        store = map_store(request)
        if store is None:
            return _error(503, "the map store is not configured")
        current = store.current(building_id)
        if current is None:
            return _error(404, f"no map of building {building_id}")
        if map_version is not None and map_version != current:
            return _conflict(current)
        return FileResponse(
            store.bundle_path(building_id, current),
            media_type="application/zip",
            filename=f"{building_id}_{current}.bnav",
        )

    app.include_router(studio_router)
    app.include_router(localize_router, dependencies=[API_KEY])
    return app
