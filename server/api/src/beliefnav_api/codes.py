"""Location codes (D-0185): the short codes on QR posters that point to a
building. They live in the map store's ``codes.json``; a code can be pointed
at another building or retired without touching any map.

On the server:
    ~/.local/bin/uv run --env-file ~/.config/beliefnav/server.env \\
        python -m beliefnav_api.codes set PJBMSC bmsce_pj --name "PJ block, BMSCE"
    ... python -m beliefnav_api.codes list
    ... python -m beliefnav_api.codes retire PJBMSC
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from beliefnav_core.mapstore import MapStore


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="beliefnav_api.codes", description=__doc__.split("\n\n")[0]
    )
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("set", help="point a code at a building")
    s.add_argument("code")
    s.add_argument("building_id")
    s.add_argument("--name", required=True, help="the building's display name")
    r = sub.add_parser("retire", help="retire a code")
    r.add_argument("code")
    sub.add_parser("list", help="every code")
    args = ap.parse_args(argv)
    data = Path(os.environ.get("BELIEFNAV_DATA", "~/bn-data")).expanduser()
    store = MapStore(data / "maps")
    if args.cmd == "set":
        print(store.set_code(args.code, args.building_id, args.name))
    elif args.cmd == "retire":
        store.retire_code(args.code)
    else:
        for code, e in sorted(store.codes().items()):
            state = "retired" if e.get("retired") else "active"
            print(f"{code}\t{e['building_id']}\t{state}\t{e['name']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
