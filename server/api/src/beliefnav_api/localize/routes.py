"""``POST /v1/localize`` (docs/06 §2.2, §3)."""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from beliefnav_api.localize.index import MapIndex
from beliefnav_api.localize.models import Models
from beliefnav_api.localize.pipeline import (
    Localizer,
    PCorrect,
    calibrator_dir,
    cov_inflation,
)
from beliefnav_api.localize.service import LocalizeQueue, Superseded
from beliefnav_core.config import LocalizationConfig
from beliefnav_core.mapstore import MapStore
from beliefnav_core.schemas import api

LOCALIZE_PATH = "/v1/localize"
JPEG_MAGIC = b"\xff\xd8"


class LocalizeService:
    """Localizers per map version, loaded on first use, and the queue."""

    def __init__(
        self,
        maps: MapStore,
        models: Callable[[], Models],
        cfg: LocalizationConfig | None = None,
        data_root: Path | None = None,
    ):
        self.maps = maps
        self.data_root = data_root
        self._models_factory = models
        self._models: Models | None = None
        self.cfg = cfg or LocalizationConfig()
        self.queue = LocalizeQueue()
        self._loaded: dict[str, Localizer] = {}
        self._lock = threading.Lock()

    def building_of(self, version: str) -> str | None:
        for b in self.maps.buildings():
            if version in self.maps.versions(b):
                return b
        return None

    def localizer(self, building: str, version: str) -> Localizer:
        with self._lock:
            if version not in self._loaded:
                if self._models is None:
                    self._models = self._models_factory()
                    warm = getattr(self._models, "warm_up", None)
                    if warm is not None:
                        warm()
                vdir = self.maps.version_dir(building, version)
                cal = calibrator_dir(version, self.data_root)
                self._loaded[version] = Localizer(
                    MapIndex.load(Path(vdir), self.cfg),
                    self._models,
                    self.cfg,
                    PCorrect(self.cfg, cal / "p_correct.json"),
                    cov_inflation(cal / "cov_inflation.json"),
                )
            return self._loaded[version]

    def warm(self) -> list[str]:
        """Load the current version of every building (at server start)."""
        out = []
        for b in self.maps.buildings():
            v = self.maps.current(b)
            if v is not None:
                self.localizer(b, v)
                out.append(v)
        return out


def _error(status: int, detail: str) -> JSONResponse:
    return JSONResponse({"detail": detail}, status_code=status)


router = APIRouter()


@router.post(
    LOCALIZE_PATH,
    response_model=api.LocalizeResponse,
    responses={
        404: {"description": "Unknown map version"},
        409: {"model": api.MapVersionConflict},
        410: {"description": "Replaced by a newer NORMAL request of the same device"},
        401: {"description": "No valid X-API-Key header"},
    },
)
async def localize(
    request: Request,
    meta: Annotated[str, Form(description="LocalizeMeta as JSON")],
    image: Annotated[UploadFile, File(description="JPEG frame")],
) -> JSONResponse:
    svc: LocalizeService | None = getattr(request.app.state, "localize", None)
    if svc is None:
        return _error(503, "the localization service is not loaded")
    try:
        m = api.LocalizeMeta.model_validate_json(meta)
    except ValidationError as e:
        return _error(422, e.errors(include_url=False)[0]["msg"])
    building = svc.building_of(m.map_version)
    if building is None:
        return _error(404, f"no map version {m.map_version}")
    current = svc.maps.current(building)
    if current != m.map_version:
        return JSONResponse(
            api.MapVersionConflict(current_map_version=current).model_dump(mode="json"),
            status_code=409,
        )
    frame = await image.read()
    if not frame.startswith(JPEG_MAGIC):
        return _error(422, "the image must be a JPEG")

    def work():
        return svc.localizer(building, m.map_version).localize(frame, m)[0]

    fut = svc.queue.submit(m.device_id, m.priority, work)
    try:
        resp = await asyncio.wrap_future(fut)
    except Superseded:
        return _error(410, "replaced by a newer request of this device")
    return JSONResponse(resp.model_dump(mode="json"))
