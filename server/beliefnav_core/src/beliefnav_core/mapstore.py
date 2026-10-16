"""The server map store and client bundles (docs/08 §9, S7.8).

Layout, one folder per building and map version::

    maps/<building_id>/current                  # text: the current version
    maps/<building_id>/<version>/manifest.json  # MapManifest of the version
    maps/<building_id>/<version>/bundle/...     # the client bundle files
    maps/<building_id>/<version>/<building_id>_<version>.bnav  # zip of bundle/

A client bundle is the folder the phone's ``BundleLoader`` reads: JSON files
named in its ``manifest.json`` with their SHA-256, all of one map version.
The ``.bnav`` file is the same files zipped for download.
"""

from __future__ import annotations

import hashlib
import io
import json
import re
import zipfile
from datetime import datetime
from pathlib import Path

from pydantic import ValidationError

from beliefnav_core.schemas import SCHEMA_VERSION, api
from beliefnav_core.schemas import maps as m
from beliefnav_core.schemas.common import Schema

# Bundle files and the contract model each must parse as. Floor rasters are
# ``floors/<f>.json`` (FloorRaster) and ``floors/<f>.png``.
REQUIRED = {
    "nav_graph.json": m.NavGraph,
    "text_anchors.json": m.TextAnchorSet,
    "calibration_client.json": m.ClientCalibration,
}
OPTIONAL = {
    "scene_graph.json": m.SceneGraph,
    "view_signatures.json": m.ViewSignatureSet,
    "wifi_fingerprints.json": m.WifiFingerprintSet,
    "poi_public.json": m.PublicPlaceSet,
}
MAX_BUNDLE_BYTES = 25 * 1024 * 1024  # docs/06 §8
# Building ids and versions name folders: no dots or slashes.
_NAME = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_VERSION = re.compile(r"^[A-Za-z0-9_-][A-Za-z0-9._-]{0,127}$")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def dump(model: Schema) -> bytes:
    return (json.dumps(model.to_json_dict(), indent=1) + "\n").encode("utf-8")


def render_bundle(
    files: dict[str, bytes],
    building_id: str,
    map_version: str,
    floors: list[int],
    created_at: datetime,
) -> dict[str, bytes]:
    """The files plus their ``manifest.json``."""
    manifest = m.BundleManifest(
        schema_version=SCHEMA_VERSION,
        building_id=building_id,
        map_version=map_version,
        created_at=created_at,
        floors=floors,
        files={name: sha256(data) for name, data in sorted(files.items())},
        size_bytes=sum(len(d) for d in files.values()),
    )
    return {**files, "manifest.json": dump(manifest)}


def zip_bundle(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name in sorted(files):
            info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, files[name])
    return buf.getvalue()


def unzip_bundle(data: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return {n: z.read(n) for n in z.namelist() if not n.endswith("/")}


def validate_bundle(
    files: dict[str, bytes], max_bytes: int = MAX_BUNDLE_BYTES
) -> list[str]:
    """Problems with a bundle; empty when it is valid."""
    problems = []
    if "manifest.json" not in files:
        return ["manifest.json is missing"]
    try:
        man = m.BundleManifest.model_validate_json(files["manifest.json"])
    except ValidationError as e:
        return [f"manifest.json: {e.error_count()} schema errors"]
    for name, h in man.files.items():
        if name not in files:
            problems.append(f"{name} is listed but missing")
        elif sha256(files[name]) != h:
            problems.append(f"{name} does not match its hash")
    extra = set(files) - set(man.files) - {"manifest.json"}
    problems += [f"{n} is not in the manifest" for n in sorted(extra)]
    total = sum(len(d) for n, d in files.items() if n != "manifest.json")
    if total != man.size_bytes:
        problems.append(f"size_bytes {man.size_bytes} differs from {total}")
    if total > max_bytes:
        problems.append(f"bundle is {total} bytes, over {max_bytes}")
    for name in REQUIRED:
        if name not in files:
            problems.append(f"{name} is required")
    versions = {man.map_version}
    for name, model in {**REQUIRED, **OPTIONAL}.items():
        if name not in files:
            continue
        try:
            doc = model.model_validate_json(files[name])
        except ValidationError as e:
            problems.append(f"{name}: {e.error_count()} schema errors")
            continue
        versions.add(doc.map_version)
    for name in files:
        if name.startswith("floors/") and name.endswith(".json"):
            try:
                m.FloorRaster.model_validate_json(files[name])
            except ValidationError as e:
                problems.append(f"{name}: {e.error_count()} schema errors")
    if len(versions) != 1:
        problems.append(f"files disagree on the map version: {sorted(versions)}")
    return problems


class MapStore:
    """Read side of the store, used by the API."""

    def __init__(self, root: Path | str):
        self.root = Path(root)

    def buildings(self) -> list[str]:
        if not self.root.is_dir():
            return []
        return sorted(p.name for p in self.root.iterdir() if (p / "current").is_file())

    def current(self, building_id: str) -> str | None:
        if not _NAME.match(building_id):
            return None
        p = self.root / building_id / "current"
        if not p.is_file():
            return None
        v = p.read_text(encoding="utf-8").strip()
        return v if _VERSION.match(v) and ".." not in v else None

    def version_dir(self, building_id: str, version: str) -> Path:
        return self.root / building_id / version

    def bundle_path(self, building_id: str, version: str) -> Path:
        return self.version_dir(building_id, version) / f"{building_id}_{version}.bnav"

    def manifest(self, building_id: str, version: str) -> m.MapManifest:
        return m.MapManifest.model_validate_json(
            (self.version_dir(building_id, version) / "manifest.json").read_bytes()
        )

    def info(self, building_id: str) -> api.BuildingInfo | None:
        v = self.current(building_id)
        if v is None:
            return None
        man = self.manifest(building_id, v)
        data = self.bundle_path(building_id, v).read_bytes()
        return api.BuildingInfo(
            building_id=building_id,
            map_version=v,
            floors=man.floors,
            bundle_bytes=len(data),
            bundle_sha256=sha256(data),
        )

    def write(
        self,
        building_id: str,
        version: str,
        bundle: dict[str, bytes],
        server_files: dict[str, bytes],
        manifest: m.MapManifest,
        make_current: bool = True,
    ) -> Path:
        """Write a version; refuses to overwrite an existing one."""
        if not _NAME.match(building_id) or not _VERSION.match(version):
            raise ValueError(f"bad building id or version: {building_id}, {version}")
        problems = validate_bundle(bundle)
        if problems:
            raise ValueError("invalid bundle: " + "; ".join(problems))
        d = self.version_dir(building_id, version)
        if d.exists():
            raise FileExistsError(f"{d} exists; map versions are never overwritten")
        for name, data in bundle.items():
            p = d / "bundle" / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
        for name, data in server_files.items():
            p = d / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
        self.bundle_path(building_id, version).write_bytes(zip_bundle(bundle))
        (d / "manifest.json").write_bytes(dump(manifest))
        if make_current:
            (self.root / building_id / "current").write_text(version + "\n")
        return d


def map_version(building_id: str, label: str, content: dict[str, bytes]) -> str:
    """``<building_id>_<label>-<8 hex>`` from the content, which is hashed
    before the version is written into it."""
    h = hashlib.sha256()
    for name in sorted(content):
        h.update(name.encode())
        h.update(sha256(content[name]).encode())
    return f"{building_id}_{label}-{h.hexdigest()[:8]}"


def json_bytes(obj) -> bytes:
    return (json.dumps(obj, indent=1) + "\n").encode("utf-8")
