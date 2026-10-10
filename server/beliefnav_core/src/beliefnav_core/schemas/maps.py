"""Map products: navigation graph, scene graph, text anchors, view signatures,
floor rasters, public places, client calibration and manifests
(docs/06 §2.3 and §2.4, docs/08 §5 to §9).

The client bundle stores view signatures in a binary file; ``ViewSignatureSet``
is their logical JSON form (used by fixtures and tools).
"""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated

from pydantic import AwareDatetime, Field, model_validator

from beliefnav_core.config import ActiveConfig
from beliefnav_core.schemas.common import (
    Box,
    Id,
    MapVersion,
    NonNegative,
    Probability,
    Schema,
    SchemaVersion,
    Sha256,
    Vec3,
)

# Navigation graph (docs/06 §2.4, docs/08 §7)


class NavNodeKind(StrEnum):
    CORRIDOR = "CORRIDOR"
    JUNCTION = "JUNCTION"
    DOOR = "DOOR"
    POI = "POI"
    STAIRS = "STAIRS"
    LIFT = "LIFT"
    ENTRANCE = "ENTRANCE"


class NavNode(Schema):
    id: Id
    floor: int
    xyz: Vec3
    kind: NavNodeKind
    scene_node: Id | None = None


class EdgeKind(StrEnum):
    WALK = "WALK"
    STAIRS = "STAIRS"
    LIFT = "LIFT"
    RAMP = "RAMP"


class NavEdge(Schema):
    id: Id
    u: Id
    v: Id
    length_m: NonNegative
    bidirectional: bool = True
    accessible: bool
    width_m: NonNegative
    floor_change: int
    kind: EdgeKind
    L_mean: Probability = Field(description="mean localizability along the edge")


def _unique(ids: list[str], what: str) -> None:
    if len(set(ids)) != len(ids):
        raise ValueError(f"{what} ids are not unique")


class NavGraph(Schema):
    schema_version: SchemaVersion
    building_id: Id
    map_version: MapVersion
    floors: list[int]
    nodes: list[NavNode]
    edges: list[NavEdge]

    @model_validator(mode="after")
    def _consistent(self) -> NavGraph:
        _unique([n.id for n in self.nodes], "node")
        _unique([e.id for e in self.edges], "edge")
        nodes = {n.id: n for n in self.nodes}
        floors = set(self.floors)
        for n in self.nodes:
            if n.floor not in floors:
                raise ValueError(f"node {n.id} is on unknown floor {n.floor}")
        for e in self.edges:
            if e.u not in nodes or e.v not in nodes:
                raise ValueError(f"edge {e.id} references a missing node")
            if nodes[e.v].floor - nodes[e.u].floor != e.floor_change:
                raise ValueError(f"edge {e.id} floor_change does not match its nodes")
        return self


# Scene graph (docs/06 §2.3, docs/08 §6)


class SceneKind(StrEnum):
    FLOOR = "FLOOR"
    AREA = "AREA"
    ROOM = "ROOM"
    OBJECT = "OBJECT"
    POI = "POI"


class Access(StrEnum):
    PUBLIC = "PUBLIC"
    STAFF = "STAFF"
    RESTRICTED = "RESTRICTED"


ClockTime = Annotated[str, Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]


class OpeningHours(Schema):
    days: Annotated[
        list[Annotated[int, Field(ge=1, le=7)]],
        Field(min_length=1, description="1 is Monday"),
    ]
    open: ClockTime
    close: ClockTime


class Knowledge(Schema):
    hours: list[OpeningHours] | None = None
    timetable_id: Id | None = None
    services: list[str] = []
    access: Access = Access.PUBLIC
    availability_prior: Probability | None = None


class BestView(Schema):
    keyframe_id: Id
    box: Box


class SceneNode(Schema):
    id: Id
    kind: SceneKind
    parent: Id | None = None
    floor: int
    xyz: Vec3
    extent: Vec3 | None = None
    nav_node: Id
    label: str
    aliases: list[str] = []
    caption: str = ""
    affordances: list[str] = []
    text_anchor_ids: list[str] = []
    class_hist: dict[str, int] = {}
    n_obs: Annotated[int, Field(ge=0)] = 0
    best_view: BestView | None = None
    embedding_idx: Annotated[int, Field(ge=-1, description="-1 when not embedded")] = -1
    knowledge: Knowledge = Field(default_factory=Knowledge)
    verified: bool = False
    verified_by: str | None = None
    updated_at: AwareDatetime


class SceneGraph(Schema):
    schema_version: SchemaVersion
    building_id: Id
    map_version: MapVersion
    nodes: list[SceneNode]

    @model_validator(mode="after")
    def _unique_ids(self) -> SceneGraph:
        _unique([n.id for n in self.nodes], "scene node")
        return self


# Text anchors (docs/08 §5)


class TextKind(StrEnum):
    ROOM_CODE = "ROOM_CODE"
    NAME = "NAME"
    GENERIC = "GENERIC"


class TextAnchor(Schema):
    id: Id
    text_raw: str
    text_norm: str
    kind: TextKind
    floor: int
    xyz: Vec3
    normal: Vec3
    n_obs: Annotated[int, Field(ge=1)]
    legibility_m: NonNegative
    char_height_m: NonNegative
    ocr_conf: Probability


class TextAnchorSet(Schema):
    schema_version: SchemaVersion
    building_id: Id
    map_version: MapVersion
    anchors: list[TextAnchor]

    @model_validator(mode="after")
    def _unique_ids(self) -> TextAnchorSet:
        _unique([a.id for a in self.anchors], "anchor")
        return self


# View signatures and localizability (docs/07 §4.2, docs/08 §8)


class ViewSignature(Schema):
    node: Id
    bin: Annotated[int, Field(ge=0)]
    descriptor: list[Annotated[int, Field(ge=-128, le=127)]]
    localizability: Probability
    alias_score: Annotated[float, Field(ge=-1.0, le=1.0)]
    text_ids: list[str] = []
    n_points: Annotated[int, Field(ge=0)]


class ViewSignatureSet(Schema):
    schema_version: SchemaVersion
    building_id: Id
    map_version: MapVersion
    heading_bins: Annotated[int, Field(gt=0)] = ActiveConfig().heading_bins
    descriptor_dim: Annotated[int, Field(gt=0)]
    signatures: list[ViewSignature]

    @model_validator(mode="after")
    def _shapes(self) -> ViewSignatureSet:
        for s in self.signatures:
            if s.bin >= self.heading_bins:
                raise ValueError(f"signature bin {s.bin} >= heading_bins")
            if len(s.descriptor) != self.descriptor_dim:
                raise ValueError("descriptor length differs from descriptor_dim")
        return self


# Wi-Fi fingerprints (docs/07 §3.4b, docs/06 §6.3)


class ApStat(Schema):
    bssid_hash: Id
    mean_rssi: float = Field(description="dBm")
    sd_rssi: Annotated[float, Field(gt=0.0, description="dB")]
    n: Annotated[int, Field(ge=1)]


class PlaceFingerprint(Schema):
    place_node: Id
    floor: int
    aps: list[ApStat] = Field(description="strongest access points first")


class WifiFingerprintSet(Schema):
    """Per place: the strongest access points seen while mapping. The phone
    disables Wi-Fi evidence when the bundle has no such file."""

    schema_version: SchemaVersion
    building_id: Id
    map_version: MapVersion
    max_aps_per_place: Annotated[int, Field(gt=0)] = 20
    fingerprints: list[PlaceFingerprint]

    @model_validator(mode="after")
    def _bounded(self) -> WifiFingerprintSet:
        for f in self.fingerprints:
            if len(f.aps) > self.max_aps_per_place:
                raise ValueError(f"place {f.place_node} has too many access points")
        return self


# Bundle and map store files (docs/08 §9)


class FloorRaster(Schema):
    """``floors/<f>.json``: how raster pixels map to the map frame."""

    floor: int
    width_px: Annotated[int, Field(gt=0)]
    height_px: Annotated[int, Field(gt=0)]
    metres_per_px: Annotated[float, Field(gt=0.0)]
    origin_x_m: float = Field(description="map x of the top-left pixel corner")
    origin_z_m: float = Field(description="map z of the top-left pixel corner")
    floor_y_m: float = Field(description="map height of the walking surface")


class PublicPlace(Schema):
    scene_node: Id
    name: str
    aliases: list[str] = []
    kind: SceneKind
    categories: list[str] = []
    floor: int
    nav_node: Id


class PublicPlaceSet(Schema):
    schema_version: SchemaVersion
    building_id: Id
    map_version: MapVersion
    places: list[PublicPlace]


class ClientCalibration(Schema):
    """``calibration_client.json``: likelihood parameters used on the phone."""

    schema_version: SchemaVersion
    map_version: MapVersion
    calibrator_version: Id
    ocr_eps_read: Probability
    ocr_eps_mis: Probability
    wifi_tau_db: Annotated[float, Field(gt=0.0)] | None = None
    floor_answer_reliability: Probability | None = None


class MapManifest(Schema):
    """``manifest.json`` of the server map store."""

    schema_version: SchemaVersion
    building_id: Id
    map_version: MapVersion
    created_at: AwareDatetime
    frame_convention: str = "M: metres, right-handed, +y up, gravity -y"
    floors: list[int]
    files: dict[str, Sha256] = Field(description="relative path to sha256")
    models: dict[str, Sha256] = Field(description="model id to checkpoint sha256")
    calibrators: dict[str, str] = Field(description="calibrator name to version")


class BundleManifest(Schema):
    """``manifest.json`` of a client bundle ``<building>_<version>.bnav``."""

    schema_version: SchemaVersion
    building_id: Id
    map_version: MapVersion
    created_at: AwareDatetime
    floors: list[int]
    files: dict[str, Sha256] = Field(description="relative path to sha256")
    size_bytes: Annotated[int, Field(ge=0)]
