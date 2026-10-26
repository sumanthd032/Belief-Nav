"""``POST /v1/localize`` (docs/06 §2.2, §3)."""

from __future__ import annotations

import asyncio
import logging
import sys
import threading
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from beliefnav_api.localize.index import MapIndex
from beliefnav_api.localize.models import Models
from beliefnav_api.localize.pipeline import Calibration, Localizer
from beliefnav_api.localize.service import LocalizeQueue, Superseded
from beliefnav_core.config import LocalizationConfig
from beliefnav_core.mapstore import MapStore
from beliefnav_core.schemas import api

LOCALIZE_PATH = "/v1/localize"
JPEG_MAGIC = b"\xff\xd8"

log = logging.getLogger("beliefnav.localize")


class Uncalibrated(RuntimeError):
    """The map version has no fitted calibrators and the config requires them."""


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
            self._evict_stale(keep=version)
            if version not in self._loaded:
                cal = Calibration(version, self.cfg, self.data_root)
                if not cal.fitted:
                    msg = (
                        f"map version {version} has no localization calibrators"
                        " (fit them with beliefnav_eval.localize_calib)"
                    )
                    if self.cfg.require_calibrators:
                        log.error("%s: refusing to localize", msg)
                        raise Uncalibrated(msg)
                    log.warning("%s: using the uncalibrated inlier prior", msg)
                if self._models is None:
                    self._models = self._models_factory()
                    warm = getattr(self._models, "warm_up", None)
                    if warm is not None:
                        warm()
                vdir = self.maps.version_dir(building, version)
                self._loaded[version] = Localizer(
                    MapIndex.load(Path(vdir), self.cfg),
                    self._models,
                    self.cfg,
                    cal.p_correct,
                    cal.inflation,
                )
            return self._loaded[version]

    def _current(self) -> set[str]:
        return {v for b in self.maps.buildings() if (v := self.maps.current(b))}

    def _evict_stale(self, keep: str | None = None) -> list[str]:
        """Drop the localizers of versions that are no longer current (after a
        publish or a roll-back), so their index leaves GPU and host memory.
        Requests already running keep their own reference."""
        current = self._current()
        stale = [v for v in self._loaded if v not in current and v != keep]
        for v in stale:
            del self._loaded[v]
            log.info("unloaded localization of %s (no longer current)", v)
        torch = sys.modules.get("torch")
        if stale and torch is not None and torch.cuda.is_available():
            torch.cuda.empty_cache()
        return stale

    def evict_stale(self) -> list[str]:
        with self._lock:
            return self._evict_stale()

    def warm(self) -> list[str]:
        """Load the current version of every building (at server start). A
        version without calibrators is logged and skipped, not fatal."""
        out = []
        for b in self.maps.buildings():
            v = self.maps.current(b)
            if v is None:
                continue
            try:
                self.localizer(b, v)
            except Uncalibrated:
                continue
            out.append(v)
        return out

    def status(self) -> list[api.LocalizationHealth]:
        """Every current or loaded version with its calibrators (``/healthz``)."""
        with self._lock:
            self._evict_stale()
            loaded = set(self._loaded)
        current = {}
        for b in self.maps.buildings():
            if v := self.maps.current(b):
                current[v] = b
        out = []
        for v in sorted(current.keys() | loaded):
            cal = Calibration(v, self.cfg, self.data_root)
            out.append(
                api.LocalizationHealth(
                    building_id=current.get(v) or self.building_of(v) or "",
                    map_version=v,
                    current=v in current,
                    loaded=v in loaded,
                    calibrated=cal.fitted,
                    p_correct_version=cal.p_correct.version,
                    cov_inflation=cal.inflation,
                    calibrators_from=cal.carried_from,
                )
            )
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
        503: {"description": "Localization not loaded, or no calibrators for the map"},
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
        run = svc.localizer(building, m.map_version).run(frame, m)
        fb = getattr(request.app.state, "feedback", None)
        if fb is not None and run.area is not None:
            # The change flags of S14.8 must never cost a localization answer.
            try:
                fb.count_localization(
                    building,
                    m.map_version,
                    run.area,
                    bool(run.resp.hypotheses),
                    datetime.now(UTC).date(),
                )
            except OSError:
                log.exception("localization outcome not counted")
        return run.resp

    fut = svc.queue.submit(m.device_id, m.priority, work)
    try:
        resp = await asyncio.wrap_future(fut)
    except Superseded:
        return _error(410, "replaced by a newer request of this device")
    except Uncalibrated as e:
        return _error(503, str(e))
    return JSONResponse(resp.model_dump(mode="json"))
