"""Visitor feedback and map change flags (S14.8, D-0221, docs/06 §2.6b).

Records go to ``$BELIEFNAV_DATA/feedback/<building_id>/``: arrival answers and
surveys as JSON lines in ``<day>.jsonl``, localization outcomes as counts per
map version and area in ``loc_<day>.json``. A record keeps the UTC day only,
never the time, the device or its key, and a localization query is never
kept on its own (PRIVACY.md). Whole day files older than the retention are
deleted, which is the 90-day rule of D-0221.
"""

from __future__ import annotations

import json
import logging
import math
import os
import re
import threading
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

from pydantic import BaseModel, Field

from beliefnav_core.config import FeedbackConfig
from beliefnav_core.mapstore import MapStore
from beliefnav_core.schemas import api
from beliefnav_core.schemas import maps as m

log = logging.getLogger("beliefnav.feedback")
_DAY_FILE = re.compile(r"^(?:loc_)?(\d{4}-\d{2}-\d{2})\.jsonl?$")


class PlaceFlag(BaseModel):
    place: str
    name: str
    floor: int | None = None
    works: int
    does_not_work: int
    flagged: bool
    last_day: str


class AreaFlag(BaseModel):
    area: str = Field(description="navigation node the queries were placed at")
    name: str = Field(description="the place at the node, else the nearest one")
    floor: int | None = None
    queries: int
    failures: int
    flagged: bool


class SurveyAnswer(BaseModel):
    day: str
    place: str | None = None
    place_name: str | None = None
    ease_rating: int | None = None
    directions_rating: int | None = None
    changes: list[api.BuildingChange] = []
    suggestion: str | None = None


class SurveySummary(BaseModel):
    answers: int
    ease_rating_mean: float | None = None
    directions_rating_mean: float | None = None
    ease_ratings: list[int] = Field(description="answers per rating, 1 to 5")
    directions_ratings: list[int] = Field(description="answers per rating, 1 to 5")
    changes: dict[api.BuildingChange, int] = Field(
        description="answers naming each change"
    )
    unchanged: int = Field(description='answers of "No": nothing was different')


class FeedbackReport(BaseModel):
    """What Map Studio shows for one map version of a building."""

    building_id: str
    map_version: str
    versions: list[str] = Field(description="map versions with records, newest first")
    retention_days: int
    since: str
    places: list[PlaceFlag]
    areas: list[AreaFlag]
    survey: SurveySummary
    reports: list[SurveyAnswer] = Field(
        description="answers naming a change or giving a suggestion, newest first"
    )


class FeedbackStore:
    def __init__(self, root: Path | str, cfg: FeedbackConfig | None = None):
        self.root = Path(root)
        self.cfg = cfg or FeedbackConfig()
        self._lock = threading.Lock()
        self._pruned: dict[str, date] = {}

    def _dir(self, building_id: str) -> Path:
        return self.root / building_id

    def add(self, building_id: str, req: api.FeedbackRequest, today: date) -> None:
        rec = {"day": today.isoformat(), **req.to_json_dict()}
        del rec["request_id"]
        with self._lock:
            d = self._dir(building_id)
            d.mkdir(parents=True, exist_ok=True)
            with (d / f"{today.isoformat()}.jsonl").open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec, sort_keys=True) + "\n")
            self._prune(building_id, today)

    def count_localization(
        self,
        building_id: str,
        map_version: str,
        area: str,
        found: bool,
        today: date,
    ) -> None:
        with self._lock:
            d = self._dir(building_id)
            d.mkdir(parents=True, exist_ok=True)
            p = d / f"loc_{today.isoformat()}.json"
            counts = json.loads(p.read_text()) if p.exists() else {}
            q, fails = counts.setdefault(map_version, {}).get(area, (0, 0))
            counts[map_version][area] = [q + 1, fails + (0 if found else 1)]
            tmp = p.with_suffix(".tmp")
            tmp.write_text(json.dumps(counts, sort_keys=True))
            os.replace(tmp, p)
            self._prune(building_id, today)

    def _prune(self, building_id: str, today: date) -> None:
        if self._pruned.get(building_id) == today:
            return
        oldest = self._oldest(today)
        for p in self._dir(building_id).iterdir():
            hit = _DAY_FILE.match(p.name)
            if hit and date.fromisoformat(hit.group(1)) < oldest:
                p.unlink()
        self._pruned[building_id] = today

    def _oldest(self, today: date) -> date:
        return today - timedelta(days=self.cfg.retention_days - 1)

    def _days(self, building_id: str, today: date, counts: bool) -> list[Path]:
        """The day files within the window: the counts or the records."""
        d = self._dir(building_id)
        if not d.is_dir():
            return []
        oldest = self._oldest(today)
        out = []
        for p in sorted(d.iterdir()):
            hit = _DAY_FILE.match(p.name)
            if (
                hit
                and p.name.startswith("loc_") == counts
                and date.fromisoformat(hit.group(1)) >= oldest
            ):
                out.append(p)
        return out

    def records(self, building_id: str, today: date) -> list[dict]:
        out = []
        for p in self._days(building_id, today, counts=False):
            with p.open(encoding="utf-8") as f:
                out.extend(json.loads(line) for line in f if line.strip())
        return out

    def localization(self, building_id: str, today: date) -> dict[str, dict]:
        """Queries and failures per map version and area, over the window."""
        total: dict[str, dict] = defaultdict(lambda: defaultdict(lambda: [0, 0]))
        for p in self._days(building_id, today, counts=True):
            for version, areas in json.loads(p.read_text()).items():
                for area, (q, fails) in areas.items():
                    total[version][area][0] += q
                    total[version][area][1] += fails
        return total

    def report(
        self,
        maps: MapStore,
        building_id: str,
        map_version: str | None,
        today: date,
    ) -> FeedbackReport:
        recs = self.records(building_id, today)
        loc = self.localization(building_id, today)
        seen = {r["map_version"] for r in recs} | set(loc)
        version = map_version or maps.current(building_id) or ""
        names = _Names(maps, building_id, version)
        cfg = self.cfg

        answers: dict[str, list[dict]] = defaultdict(list)
        surveys = []
        for r in recs:
            if r["map_version"] != version:
                continue
            if r["kind"] == api.FeedbackKind.ARRIVAL:
                answers[r["place"]].append(r)
            else:
                surveys.append(r)
        places = []
        for place, rs in answers.items():
            bad = sum(r["answer"] == api.ArrivalAnswer.DOES_NOT_WORK for r in rs)
            name, floor = names.place(place)
            places.append(
                PlaceFlag(
                    place=place,
                    name=name,
                    floor=floor,
                    works=len(rs) - bad,
                    does_not_work=bad,
                    flagged=bad >= cfg.place_min_failures
                    and bad / len(rs) >= cfg.place_failure_share,
                    last_day=max(r["day"] for r in rs),
                )
            )
        places.sort(key=lambda f: (not f.flagged, -f.does_not_work, f.name))
        areas = []
        for area, (q, fails) in loc.get(version, {}).items():
            name, floor = names.area(area)
            areas.append(
                AreaFlag(
                    area=area,
                    name=name,
                    floor=floor,
                    queries=q,
                    failures=fails,
                    flagged=q >= cfg.area_min_queries
                    and fails / q >= cfg.area_failure_share,
                )
            )
        areas.sort(key=lambda f: (not f.flagged, -f.failures / f.queries, f.area))

        def ratings(key: str) -> tuple[list[int], float | None]:
            vals = [r[key] for r in surveys if r.get(key) is not None]
            hist = [sum(v == k for v in vals) for k in range(1, 6)]
            return hist, (round(sum(vals) / len(vals), 2) if vals else None)

        ease_hist, ease_mean = ratings("ease_rating")
        directions_hist, directions_mean = ratings("directions_rating")
        changes = {c: 0 for c in api.BuildingChange}
        for r in surveys:
            for c in r.get("changes") or []:
                changes[api.BuildingChange(c)] += 1
        reports = [
            SurveyAnswer(
                day=r["day"],
                place=r.get("place"),
                place_name=names.place(r["place"])[0] if r.get("place") else None,
                ease_rating=r.get("ease_rating"),
                directions_rating=r.get("directions_rating"),
                changes=r.get("changes") or [],
                suggestion=r.get("suggestion"),
            )
            for r in sorted(surveys, key=lambda r: r["day"], reverse=True)
            if r.get("suggestion") or r.get("changes")
        ]
        return FeedbackReport(
            building_id=building_id,
            map_version=version,
            versions=sorted(seen, reverse=True),
            retention_days=cfg.retention_days,
            since=self._oldest(today).isoformat(),
            places=places,
            areas=areas,
            survey=SurveySummary(
                answers=len(surveys),
                ease_rating_mean=ease_mean,
                directions_rating_mean=directions_mean,
                ease_ratings=ease_hist,
                directions_ratings=directions_hist,
                changes=changes,
                unchanged=sum(r.get("changes") == [] for r in surveys),
            ),
            reports=reports,
        )


class _Names:
    """Display names of scene nodes and navigation nodes in one map version:
    a node without a place of its own takes the nearest place of its floor."""

    def __init__(self, maps: MapStore, building_id: str, version: str):
        self.scene: dict[str, tuple[str, int]] = {}
        self.nav: dict[str, tuple[str, int]] = {}
        self.nodes: dict[str, m.NavNode] = {}
        d = maps.version_dir(building_id, version) / "bundle"
        try:
            places = m.PublicPlaceSet.model_validate_json(
                (d / "poi_public.json").read_bytes()
            ).places
            graph = m.NavGraph.model_validate_json((d / "nav_graph.json").read_bytes())
        except (OSError, ValueError):
            log.warning("no place names for %s %s", building_id, version)
            return
        for p in places:
            self.scene[p.scene_node] = (p.name, p.floor)
            self.nav.setdefault(p.nav_node, (p.name, p.floor))
        self.nodes = {n.id: n for n in graph.nodes}

    def place(self, scene_node: str) -> tuple[str, int | None]:
        return self.scene.get(scene_node, (scene_node, None))

    def area(self, nav_node: str) -> tuple[str, int | None]:
        if nav_node in self.nav:
            return self.nav[nav_node]
        node = self.nodes.get(nav_node)
        if node is None:
            return nav_node, None
        near = [
            (math.dist(node.xyz, self.nodes[k].xyz), name)
            for k, (name, floor) in self.nav.items()
            if floor == node.floor and k in self.nodes
        ]
        if not near:
            return nav_node, node.floor
        return f"near {min(near)[1]}", node.floor
