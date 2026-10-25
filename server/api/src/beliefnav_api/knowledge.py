"""Apply a building's knowledge rules (``beliefnav_need.knowledge``) to its
current map as a Map Studio draft, and optionally publish the draft as a new
version (calibrators carried, D-0170).

    ~/.local/bin/uv run --env-file ~/.config/beliefnav/server.env \\
        python -m beliefnav_api.knowledge need/configs/bmsce_pj.json [--publish]
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from beliefnav_api.studio.drafts import DraftStore
from beliefnav_core.mapstore import MapStore
from beliefnav_need.knowledge import KnowledgeRules, apply


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("rules", type=Path)
    ap.add_argument("--user", default="claude")
    ap.add_argument("--publish", action="store_true")
    a = ap.parse_args(argv)
    rules = KnowledgeRules.load(a.rules)
    data = Path(os.environ.get("BELIEFNAV_DATA", "~/bn-data")).expanduser()
    maps = MapStore(data / "maps")
    drafts = DraftStore(data / "studio" / "drafts", maps, data)
    meta = drafts.create(rules.building_id, None, a.user)
    scene, touched = apply(drafts.product(meta["id"], "scene_graph"), rules)
    drafts.put_product(meta["id"], "scene_graph", scene.model_dump(mode="json"), a.user)
    print(json.dumps({"draft": meta["id"], "base": meta["base_version"]}))
    for name, ids in touched.items():
        print(f"{name}: {len(ids)}")
    if a.publish:
        print("published", drafts.publish(meta["id"], a.user))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
