"""FastAPI application: ``/v1/need``, ``/v1/verify`` and ``/healthz``.

The services are attached to ``app.state`` after creation, so the OpenAPI
document can be generated without loading any model. Query images are read
into memory for the request only and never written anywhere (PRIVACY.md).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from beliefnav_core.schemas import SCHEMA_VERSION, api
from beliefnav_core.schemas.common import Schema
from beliefnav_need.model import PromptTemplate
from beliefnav_need.service import NeedService, RequestError, StubVerifier

SERVER_VERSION = "0.1.0"
JPEG_MAGIC = b"\xff\xd8"
CONFLICT = {409: {"model": api.MapVersionConflict}}


def _json(model: Schema, status: int = 200) -> JSONResponse:
    return JSONResponse(model.to_json_dict(), status_code=status)


def _conflict(current: str) -> JSONResponse:
    return _json(api.MapVersionConflict(current_map_version=current), 409)


def _error(status: int, detail: str) -> JSONResponse:
    return JSONResponse({"detail": detail}, status_code=status)


def create_app(clock: Callable[[], datetime] | None = None) -> FastAPI:
    now = clock or (lambda: datetime.now(UTC))
    app = FastAPI(
        title="BeliefNav server",
        version=SERVER_VERSION,
        description=f"Contracts {SCHEMA_VERSION}; see docs/06 §2.",
    )

    def need_service(request: Request) -> NeedService | None:
        return getattr(request.app.state, "need", None)

    @app.get("/healthz", response_model=api.HealthResponse)
    def healthz(request: Request) -> JSONResponse:
        svc = need_service(request)
        if svc is None:
            return _json(
                api.HealthResponse(
                    status=api.HealthStatus.DEGRADED,
                    server_version=SERVER_VERSION,
                    map_versions={},
                )
            )
        hashes = {"need_model": svc.pipe.model.name}
        for name in ("score", "expand"):
            t = PromptTemplate.load(name, svc.pipe.model.template_version)
            hashes[f"prompt_{name}_{t.version}"] = t.sha256
        return _json(
            api.HealthResponse(
                status=api.HealthStatus.OK,
                server_version=SERVER_VERSION,
                map_versions={svc.nav.building_id: svc.map_version},
                model_hashes=hashes,
            )
        )

    @app.post("/v1/need", response_model=api.NeedResponse, responses=CONFLICT)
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

    @app.post("/v1/verify", response_model=api.VerifyResponse, responses=CONFLICT)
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
        return _json(verifier.handle(m, svc.pipe, now()))

    return app
