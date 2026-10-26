"""Apply a building's knowledge rules (``beliefnav_need.knowledge``) to its
current map as a Map Studio draft, optionally with place proposals for the
review (S12.1, S12.2), and optionally publish the draft as a new version
(calibrators carried, D-0170).

    ~/.local/bin/uv run --env-file ~/.config/beliefnav/server.env \\
        python -m beliefnav_api.knowledge need/configs/bmsce_pj.json [--publish]
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from beliefnav_api.studio.drafts import DraftStore
from beliefnav_core.config import StudioConfig
from beliefnav_core.mapstore import MapStore
from beliefnav_need.knowledge import KnowledgeRules, apply, merge_duplicates


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("rules", type=Path)
    ap.add_argument("--user", default="system")
    ap.add_argument("--publish", action="store_true")
    ap.add_argument(
        "--merge-duplicates",
        action="store_true",
        help="merge points of interest entered twice (StudioConfig)",
    )
    ap.add_argument(
        "--proposals",
        type=Path,
        help="pois.json of beliefnav_eval.proposals, for the draft's review",
    )
    a = ap.parse_args(argv)
    rules = KnowledgeRules.load(a.rules)
    data = Path(os.environ.get("BELIEFNAV_DATA", "~/bn-data")).expanduser()
    maps = MapStore(data / "maps")
    drafts = DraftStore(data / "studio" / "drafts", maps, data)
    meta = drafts.create(rules.building_id, None, a.user)
    scene, touched = apply(drafts.product(meta["id"], "scene_graph"), rules)
    if a.merge_duplicates:
        sc = StudioConfig()
        scene, merged = merge_duplicates(
            scene, sc.duplicate_place_m, sc.duplicate_never
        )
        for keep, others in merged:
            print(f"merged {others} into {keep}")
    drafts.put_product(meta["id"], "scene_graph", scene.model_dump(mode="json"), a.user)
    print(json.dumps({"draft": meta["id"], "base": meta["base_version"]}))
    if a.proposals:
        props = json.loads(a.proposals.read_text())["proposals"]
        same = StudioConfig().proposal_same_place_m
        print(drafts.put_proposals(meta["id"], props, a.user, same))
    for name, ids in touched.items():
        print(f"{name}: {len(ids)}")
    if a.publish:
        print("published", drafts.publish(meta["id"], a.user))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
