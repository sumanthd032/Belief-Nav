"""Data contracts shared by the phone, the server and the tools.

``REGISTRY`` lists every top-level model by family. Each one is exported as a
JSON Schema to ``schemas/<family>/v1/<Model>.schema.json`` and has example
payloads in ``fixtures/payloads`` that the Kotlin models must read and write
back unchanged.
"""

from pydantic import BaseModel

from beliefnav_core.schemas.api import (
    BuildingInfo,
    FeedbackRequest,
    HealthResponse,
    LocalizeMeta,
    LocalizeResponse,
    LocationCode,
    MapVersionConflict,
    NeedRequest,
    NeedResponse,
    VerifyMeta,
    VerifyResponse,
)
from beliefnav_core.schemas.belief import BeliefSummary
from beliefnav_core.schemas.capture import (
    Annotation,
    CaptureFrame,
    CaptureSession,
    CaptureSummary,
    ClockSample,
    DeviceSample,
    WifiScan,
)
from beliefnav_core.schemas.common import SCHEMA_VERSION, Schema
from beliefnav_core.schemas.eventlog import EventLine
from beliefnav_core.schemas.maps import (
    BundleManifest,
    ClientCalibration,
    FloorRaster,
    MapManifest,
    NavGraph,
    PublicPlaceSet,
    SceneGraph,
    TextAnchorSet,
    ViewSignatureSet,
    WifiFingerprintSet,
)
from beliefnav_core.schemas.study import StudySession

REGISTRY: dict[str, dict[str, type[BaseModel]]] = {
    "api": {
        m.__name__: m
        for m in (
            LocalizeMeta,
            LocalizeResponse,
            NeedRequest,
            NeedResponse,
            VerifyMeta,
            VerifyResponse,
            MapVersionConflict,
            HealthResponse,
            BuildingInfo,
            LocationCode,
            FeedbackRequest,
        )
    },
    "belief": {"BeliefSummary": BeliefSummary},
    "map": {
        m.__name__: m
        for m in (
            NavGraph,
            SceneGraph,
            TextAnchorSet,
            ViewSignatureSet,
            FloorRaster,
            PublicPlaceSet,
            ClientCalibration,
            MapManifest,
            BundleManifest,
            WifiFingerprintSet,
        )
    },
    "eventlog": {"Event": EventLine},
    "capture": {
        m.__name__: m
        for m in (
            CaptureSession,
            CaptureFrame,
            WifiScan,
            Annotation,
            ClockSample,
            DeviceSample,
            CaptureSummary,
        )
    },
    "study": {"StudySession": StudySession},
}

__all__ = ["REGISTRY", "SCHEMA_VERSION", "Schema"]
