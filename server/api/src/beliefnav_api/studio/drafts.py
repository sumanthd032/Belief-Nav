"""Map Studio drafts (S8.1, S8.4 to S8.7).

A draft is a working copy of a published map version's editable files:
the navigation graph, the place graph (with its knowledge) and the text
anchors, plus the mapping run's POI proposals (S7.11) with their review
status, and a log of every edit. Publishing turns a draft into a new map
version through ``mapstore.republish``; a published version is never
edited in place (``ARCHITECTURE.md §4.3``).

Layout: ``<root>/<draft_id>/{meta.json, nav_graph.json, scene_graph.json,
text_anchors.json, proposals.json, edits.jsonl}``.
"""

from __future__ import annotations

import csv
import functools
import io
import json
import re
import secrets
import threading
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from beliefnav_api.localize.pipeline import carry_calibrators, has_calibrators
from beliefnav_core import mapstore
from beliefnav_core.schemas import maps as m
from beliefnav_core.text import normalise_text
from beliefnav_need.availability import Slot, Timetable

PRODUCT_MODELS = {
    "nav_graph": m.NavGraph,
    "scene_graph": m.SceneGraph,
    "text_anchors": m.TextAnchorSet,
}
OPEN, PUBLISHED, DISCARDED = "open", "published", "discarded"
_ID = re.compile(r"^d[0-9a-f]{12}$")


def now() -> datetime:
    return datetime.now(UTC)


def run_dir_of(version_dir: Path, data_root: Path) -> Path | None:
    """The mapping run a version was published from: its ``--name`` (or
    ``--out``) in the recorded command."""
    rj = version_dir / "run.json"
    if not rj.exists():
        return None
    cmd = json.loads(rj.read_text()).get("command", "").split()
    for flag, base in (("--out", None), ("--name", data_root / "mapping_runs")):
        if flag in cmd and cmd.index(flag) + 1 < len(cmd):
            v = cmd[cmd.index(flag) + 1]
            return Path(v) if base is None else base / v
    return None


def _locked(fn):
    """Run a draft write under that draft's lock: FastAPI runs these routes in
    a thread pool, and each one reads, changes and writes the draft's files."""

    @functools.wraps(fn)
    def run(self, draft_id, *args, **kwargs):
        with self._draft_lock(draft_id):
            return fn(self, draft_id, *args, **kwargs)

    return run


class CalibratorsMissing(RuntimeError):
    """A roll-back target without localization calibrators that cannot take
    the current version's, because it comes from another reconstruction."""


class DraftStore:
    def __init__(self, root: Path | str, maps: mapstore.MapStore, data_root: Path):
        self.root = Path(root)
        self.maps = maps
        self.data_root = data_root
        self._locks: dict[str, threading.RLock] = {}
        self._locks_guard = threading.Lock()
        # Publish and roll-back both change the building's current version
        # and version numbering.
        self._maps_lock = threading.RLock()

    def _draft_lock(self, draft_id: str) -> threading.RLock:
        with self._locks_guard:
            return self._locks.setdefault(draft_id, threading.RLock())

    # Reading.

    def dir(self, draft_id: str) -> Path:
        if not _ID.match(draft_id):
            raise KeyError(draft_id)
        d = self.root / draft_id
        if not (d / "meta.json").exists():
            raise KeyError(draft_id)
        return d

    def meta(self, draft_id: str) -> dict:
        return json.loads((self.dir(draft_id) / "meta.json").read_text())

    def list(self, building_id: str | None = None) -> list[dict]:
        if not self.root.is_dir():
            return []
        out = []
        for d in sorted(self.root.iterdir()):
            if (d / "meta.json").exists():
                meta = json.loads((d / "meta.json").read_text())
                if building_id is None or meta["building_id"] == building_id:
                    out.append(meta)
        return out

    def product(self, draft_id: str, name: str):
        model = PRODUCT_MODELS[name]
        return model.model_validate_json(
            (self.dir(draft_id) / f"{name}.json").read_bytes()
        )

    def proposals(self, draft_id: str) -> list[dict]:
        p = self.dir(draft_id) / "proposals.json"
        return json.loads(p.read_text())["proposals"] if p.exists() else []

    def edits(self, draft_id: str) -> list[dict]:
        p = self.dir(draft_id) / "edits.jsonl"
        if not p.exists():
            return []
        return [json.loads(x) for x in p.read_text().splitlines() if x.strip()]

    # Writing.

    def _meta_write(self, draft_id: str, meta: dict) -> None:
        (self.dir(draft_id) / "meta.json").write_text(json.dumps(meta, indent=1) + "\n")

    def _log(self, draft_id: str, user: str, kind: str, detail: dict) -> None:
        with (self.dir(draft_id) / "edits.jsonl").open("a", encoding="utf-8") as f:
            f.write(
                json.dumps(
                    {"t": now().isoformat(), "user": user, "kind": kind, **detail}
                )
                + "\n"
            )
        meta = self.meta(draft_id)
        meta["updated_at"] = now().isoformat()
        meta["edits"] = meta.get("edits", 0) + 1
        self._meta_write(draft_id, meta)

    def _require_open(self, draft_id: str) -> dict:
        meta = self.meta(draft_id)
        if meta["status"] != OPEN:
            raise PermissionError(f"draft {draft_id} is {meta['status']}")
        return meta

    def create(self, building_id: str, base_version: str | None, user: str) -> dict:
        base_version = base_version or self.maps.current(building_id)
        if base_version is None or base_version not in self.maps.versions(building_id):
            raise FileNotFoundError(f"no version {base_version} of {building_id}")
        vdir = self.maps.version_dir(building_id, base_version)
        draft_id = "d" + secrets.token_hex(6)
        d = self.root / draft_id
        d.mkdir(parents=True)
        for name in PRODUCT_MODELS:
            (d / f"{name}.json").write_bytes((vdir / f"{name}.json").read_bytes())
        run = run_dir_of(vdir, self.data_root)
        pois = run / "stages" / "pois" / "pois.json" if run else None
        if pois is not None and pois.exists():
            props = json.loads(pois.read_text())["proposals"]
            (d / "proposals.json").write_text(
                json.dumps({"proposals": props}, indent=1) + "\n"
            )
        meta = {
            "id": draft_id,
            "building_id": building_id,
            "base_version": base_version,
            "run_dir": str(run) if run else None,
            "created_by": user,
            "created_at": now().isoformat(),
            "updated_at": now().isoformat(),
            "status": OPEN,
            "edits": 0,
        }
        (d / "meta.json").write_text(json.dumps(meta, indent=1) + "\n")
        return meta

    @_locked
    def put_product(self, draft_id: str, name: str, doc: dict, user: str) -> None:
        """Replace a product file after checking it against its contract and
        the draft's building and base version."""
        meta = self._require_open(draft_id)
        model = PRODUCT_MODELS[name].model_validate(doc)
        if model.building_id != meta["building_id"]:
            raise ValueError("the building does not match the draft")
        if name == "scene_graph":
            nav = self.product(draft_id, "nav_graph")
            nodes = {n.id for n in nav.nodes}
            bad = [n.id for n in model.nodes if n.nav_node not in nodes]
            if bad:
                raise ValueError(f"places on missing graph nodes: {bad[:5]}")
        if name == "nav_graph":
            scene = self.product(draft_id, "scene_graph")
            nodes = {n.id for n in model.nodes}
            bad = [n.id for n in scene.nodes if n.nav_node not in nodes]
            if bad:
                raise ValueError(f"the graph drops nodes that places use: {bad[:5]}")
        before = self.product(draft_id, name)
        (self.dir(draft_id) / f"{name}.json").write_bytes(mapstore.dump(model))
        self._log(draft_id, user, f"put_{name}", summary_diff(name, before, model))

    @_locked
    def decide(
        self,
        draft_id: str,
        proposal_id: str,
        decision: str,
        user: str,
        name: str | None = None,
        target: str | None = None,
        affordances: list[str] | None = None,
    ) -> dict:
        """Accept (a new point of interest in the place graph at the nearest
        graph node of its floor, with the proposal's caption and the
        affordances the reviewer kept, by default the suggested ones), reject,
        or merge a POI proposal into an existing place (a duplicate: nothing
        is added)."""
        self._require_open(draft_id)
        props = self.proposals(draft_id)
        p = next((x for x in props if x["id"] == proposal_id), None)
        if p is None:
            raise KeyError(proposal_id)
        if p["status"] != "proposed":
            raise ValueError(f"proposal {proposal_id} is already {p['status']}")
        if decision == "reject":
            p["status"] = "rejected"
        elif decision == "merge":
            scene = self.product(draft_id, "scene_graph")
            if target not in {n.id for n in scene.nodes}:
                raise ValueError(f"no place {target} to merge into")
            p["status"] = "merged"
            p["merged_into"] = target
        elif decision == "accept":
            nav = self.product(draft_id, "nav_graph")
            scene = self.product(draft_id, "scene_graph")
            on_floor = [n for n in nav.nodes if n.floor == p["floor"]]
            if not on_floor:
                raise ValueError(f"no graph on floor {p['floor']}")
            xyz = np.asarray(p["xyz"])
            near = min(
                on_floor, key=lambda n: float(np.linalg.norm(np.asarray(n.xyz) - xyz))
            )
            # Proposal runs number their proposals alike, so an id may already
            # be a place accepted from an earlier run.
            taken = {n.id for n in scene.nodes}
            sid, k = f"s_{proposal_id}", 1
            while sid in taken:
                sid, k = f"s_{proposal_id}_{k}", k + 1
            label = name or p["label"][:1].upper() + p["label"][1:]
            scene.nodes.append(
                m.SceneNode(
                    id=sid,
                    kind=m.SceneKind.POI,
                    parent=f"floor_{p['floor']}",
                    floor=p["floor"],
                    xyz=p["xyz"],
                    nav_node=near.id,
                    label=label,
                    caption=p.get("caption", ""),
                    affordances=list(
                        p.get("affordances", []) if affordances is None else affordances
                    ),
                    class_hist={p["label"]: p["n_views"]},
                    n_obs=p["n_views"],
                    verified=True,
                    verified_by=user,
                    updated_at=now(),
                )
            )
            (self.dir(draft_id) / "scene_graph.json").write_bytes(mapstore.dump(scene))
            p["status"] = "accepted"
            p["scene_node"] = sid
        else:
            raise ValueError("decision must be accept, reject or merge")
        p["decided_by"] = user
        (self.dir(draft_id) / "proposals.json").write_text(
            json.dumps({"proposals": props}, indent=1) + "\n"
        )
        self._log(draft_id, user, f"{decision}_proposal", {"proposal": proposal_id})
        return p

    @_locked
    def put_proposals(
        self, draft_id: str, proposals: list[dict], user: str, same_place_m: float
    ) -> dict:
        """Replace an open draft's proposals (from ``beliefnav_eval.proposals``,
        S12.1). A proposal within ``same_place_m`` of a place of its floor that
        already carries its class is a duplicate and is merged at once, so the
        review shows only what the map lacks."""
        self._require_open(draft_id)
        if any(p.get("status") != "proposed" for p in self.proposals(draft_id)):
            raise ValueError("the draft has decided proposals; start a new draft")
        scene = self.product(draft_id, "scene_graph")
        merged = 0
        for p in proposals:
            missing = {"id", "label", "floor", "xyz", "n_views"} - set(p)
            if missing:
                raise ValueError(f"proposal without {sorted(missing)}")
            p["status"] = "proposed"
            xyz = np.asarray(p["xyz"])
            same = [
                n
                for n in scene.nodes
                if n.floor == p["floor"]
                and (p["label"] in n.class_hist or n.label.lower() == p["label"])
                and float(np.linalg.norm(np.asarray(n.xyz) - xyz)) <= same_place_m
            ]
            if same:
                p.update(status="merged", merged_into=same[0].id, decided_by="auto")
                merged += 1
        (self.dir(draft_id) / "proposals.json").write_text(
            json.dumps({"proposals": proposals}, indent=1) + "\n"
        )
        summary = {"proposals": len(proposals), "merged_as_duplicates": merged}
        self._log(draft_id, user, "put_proposals", summary)
        return summary

    def timetables(self, draft_id: str) -> list[Timetable]:
        p = self.dir(draft_id) / "timetables.json"
        if not p.exists():
            return []
        return [
            Timetable.model_validate(t) for t in json.loads(p.read_text())["timetables"]
        ]

    @_locked
    def import_timetables(self, draft_id: str, text: str, user: str) -> dict:
        """Class timetables from CSV with the columns room, day, start, end
        and label (``docs/08 §6``). A room is matched by its name or an
        alias; its timetable replaces the earlier one and its knowledge
        points to it. Unmatched rooms are reported, not guessed."""
        self._require_open(draft_id)
        scene = self.product(draft_id, "scene_graph")
        names: dict[str, str] = {}
        for n in scene.nodes:
            if n.kind == m.SceneKind.ROOM:
                for t in (n.label, *n.aliases):
                    names.setdefault(normalise_text(t), n.id)
        slots: dict[str, list[Slot]] = {}
        unmatched, bad = set(), []
        rows = csv.DictReader(io.StringIO(text))
        need = {"room", "day", "start", "end", "label"}
        if not rows.fieldnames or not need <= {
            f.strip().lower() for f in rows.fieldnames
        }:
            raise ValueError("the CSV needs the columns room, day, start, end, label")
        for i, raw in enumerate(rows, start=2):
            r = {k.strip().lower(): (v or "").strip() for k, v in raw.items() if k}
            sid = names.get(normalise_text(r["room"]))
            if sid is None:
                unmatched.add(r["room"])
                continue
            try:
                slot = Slot(
                    day=_day(r["day"]),
                    start=_hhmm(r["start"]),
                    end=_hhmm(r["end"]),
                    activity=r["label"],
                )
            except ValueError as e:
                bad.append(f"line {i}: {e}")
                continue
            if slot.start >= slot.end:
                bad.append(f"line {i}: the end is not after the start")
                continue
            slots.setdefault(sid, []).append(slot)
        if bad:
            raise ValueError("; ".join(bad[:10]))
        tts = {t.id: t for t in self.timetables(draft_id)}
        nodes = []
        for n in scene.nodes:
            if n.id in slots:
                tid = f"tt_{n.id}"
                tts[tid] = Timetable(
                    id=tid, slots=sorted(slots[n.id], key=lambda x: (x.day, x.start))
                )
                n = n.model_copy(
                    update={
                        "knowledge": n.knowledge.model_copy(
                            update={"timetable_id": tid}
                        ),
                        "updated_at": now(),
                    }
                )
            nodes.append(n)
        (self.dir(draft_id) / "scene_graph.json").write_bytes(
            mapstore.dump(scene.model_copy(update={"nodes": nodes}))
        )
        (self.dir(draft_id) / "timetables.json").write_text(
            json.dumps(
                {"timetables": [t.model_dump(mode="json") for t in tts.values()]},
                indent=1,
            )
            + "\n"
        )
        report = {
            "rooms": len(slots),
            "slots": sum(len(v) for v in slots.values()),
            "unmatched": sorted(unmatched),
        }
        self._log(draft_id, user, "import_timetables", report)
        return report

    def diff(self, draft_id: str) -> dict:
        meta = self.meta(draft_id)
        vdir = self.maps.version_dir(meta["building_id"], meta["base_version"])
        out = {}
        for name, model in PRODUCT_MODELS.items():
            base = model.model_validate_json((vdir / f"{name}.json").read_bytes())
            out[name] = summary_diff(name, base, self.product(draft_id, name))
        return out

    @_locked
    def publish(self, draft_id: str, user: str) -> str:
        with self._maps_lock:
            return self._publish(draft_id, user)

    def _publish(self, draft_id: str, user: str) -> str:
        meta = self._require_open(draft_id)
        b = meta["building_id"]
        # Checked before anything is written: a version that would answer
        # localization with 503 is not published.
        source = self.calibrator_source(b, meta["base_version"])
        label = f"v{len(self.maps.versions(b)) + 1}"
        replace = {
            f"{name}.json": (self.dir(draft_id) / f"{name}.json").read_bytes()
            for name in PRODUCT_MODELS
        }
        extra = {}
        tt = self.dir(draft_id) / "timetables.json"
        if tt.exists():
            extra["timetables.json"] = tt.read_bytes()
        studio = {
            "draft": draft_id,
            "base_version": meta["base_version"],
            "published_by": user,
            "edits": self.edits(draft_id),
        }
        version, _ = mapstore.republish(
            self.maps,
            b,
            meta["base_version"],
            replace,
            label,
            now(),
            {**extra, "studio.json": mapstore.json_bytes(studio)},
        )
        # The keyframes and points are the base's, so calibrators of the same
        # reconstruction stay valid; copy them before the version goes live.
        carried = carry_calibrators(
            source, version, self.data_root, {"draft": draft_id}
        )
        self.maps.set_current(b, version)
        meta.update(
            {"status": PUBLISHED, "published_version": version, "published_by": user}
        )
        self._meta_write(draft_id, meta)
        self._log(
            draft_id, user, "publish", {"version": version, "calibrators": carried}
        )
        return version

    def reconstruction_of(self, building_id: str, version: str) -> str:
        """The pipeline publish a version comes from: Studio publishes record
        their base in ``studio.json`` and keep its keyframes and points."""
        versions = set(self.maps.versions(building_id))
        seen = set()
        v = version
        while v not in seen:
            seen.add(v)
            p = self.maps.version_dir(building_id, v) / "studio.json"
            base = json.loads(p.read_text()).get("base_version") if p.exists() else None
            if base not in versions:
                return v
            v = base
        return v

    def roll_to(self, building_id: str, version: str, user: str) -> bool:
        """Make a published version current again (roll back or forward).
        A target without calibrators takes the current version's when both
        come from the same reconstruction; otherwise it is refused, because
        localization would answer 503 until a refit. Returns whether
        calibrators were carried."""
        with self._maps_lock:
            return self._roll_to(building_id, version, user)

    def _roll_to(self, building_id: str, version: str, user: str) -> bool:
        if version not in self.maps.versions(building_id):
            raise FileNotFoundError(f"no version {version} of {building_id}")
        source = self.calibrator_source(building_id, version)
        carried = source != version and carry_calibrators(
            source, version, self.data_root, {"rolled_back_by": user}
        )
        self.maps.set_current(building_id, version)
        return carried

    def calibrator_source(self, building_id: str, version: str) -> str:
        """The version whose localization calibrators serve ``version``
        (D-0160, D-0170): its own, else the current version's when both come
        from the same reconstruction. Raises ``CalibratorsMissing`` otherwise,
        so nothing goes live that localization would answer with 503."""
        if has_calibrators(version, self.data_root):
            return version
        cur = self.maps.current(building_id)
        same = cur is not None and self.reconstruction_of(
            building_id, cur
        ) == self.reconstruction_of(building_id, version)
        if same and has_calibrators(cur, self.data_root):
            return cur
        raise CalibratorsMissing(
            f"{version} has no localization calibrators and does not share the"
            f" reconstruction of the current version {cur}; refit them"
            " (localization harness, then beliefnav_eval.localize_calib) first"
        )


def _by_id(items) -> dict:
    return {x.id: x.model_dump(mode="json") for x in items}


def summary_diff(name: str, before, after) -> dict:
    """Added, removed and changed item ids of a product."""
    if name == "nav_graph":
        parts = {
            "nodes": (before.nodes, after.nodes),
            "edges": (before.edges, after.edges),
        }
    elif name == "scene_graph":
        parts = {"places": (before.nodes, after.nodes)}
    else:
        parts = {"anchors": (before.anchors, after.anchors)}
    out = {}
    for key, (a, b) in parts.items():
        da, db = _by_id(a), _by_id(b)
        out[key] = {
            "added": sorted(set(db) - set(da)),
            "removed": sorted(set(da) - set(db)),
            "changed": sorted(k for k in set(da) & set(db) if da[k] != db[k]),
        }
    return out


_DAYS = {"mon": 1, "tue": 2, "wed": 3, "thu": 4, "fri": 5, "sat": 6, "sun": 7}


def _day(text: str) -> int:
    t = text.strip().lower()
    if t.isdigit() and 1 <= int(t) <= 7:
        return int(t)
    if t[:3] in _DAYS:
        return _DAYS[t[:3]]
    raise ValueError(f"day {text!r} is not 1 to 7 or a day name")


def _hhmm(text: str) -> str:
    t = text.strip().replace(".", ":")
    mt = re.fullmatch(r"(\d{1,2}):(\d{2})", t)
    if not mt or int(mt.group(1)) > 23 or int(mt.group(2)) > 59:
        raise ValueError(f"time {text!r} is not HH:MM")
    return f"{int(mt.group(1)):02d}:{mt.group(2)}"
