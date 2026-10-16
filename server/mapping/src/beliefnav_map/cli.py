"""``beliefnav-map``: the mapping pipeline's command line (docs/08, Step 7)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from beliefnav_core.config import ValidatorConfig


def cmd_validate(args: argparse.Namespace) -> int:
    from beliefnav_map import session, validate

    cfg = ValidatorConfig()
    worst = 0
    for d in args.sessions:
        s = session.load(d)
        r = validate.validate(s, cfg)
        out = Path(args.out) if args.out else s.path / "validation"
        _, h = validate.write(r, out, cfg)
        print(f"{r.status}  {r.session_id}  {h}")
        for c in r.checks:
            if c.status != validate.PASS:
                print(f"  {c.status} {c.name}: {c.summary}")
        worst = max(
            worst, {validate.PASS: 0, validate.WARN: 0, validate.FAIL: 1}[r.status]
        )
    return worst


def cmd_run(args: argparse.Namespace) -> int:
    from beliefnav_core.config import VideoKeyframeConfig
    from beliefnav_map.pipeline import Pipeline, default_run_dir
    from beliefnav_map.stages import default_stages, override, video_stages

    run_dir = Path(args.out) if args.out else default_run_dir(args.name)
    videos = [p.is_file() for p in args.sessions]
    if any(videos) and not all(videos):
        raise SystemExit("give either session folders or video files, not both")
    if all(videos):
        stages = video_stages(VideoKeyframeConfig(floor=args.floor))
    else:
        if args.floor is not None:
            raise SystemExit("--floor is for videos; sessions carry their floors")
        stages = default_stages()
    if args.config:
        stages = override(stages, json.loads(Path(args.config).read_text()))
    p = Pipeline(stages)
    outcomes = p.run(
        run_dir, args.sessions, until=args.until, force=tuple(args.force or ())
    )
    for o in outcomes:
        print(
            f"{o.status:7} {o.seconds:8.1f} s  {o.name}  {o.result.get('summary', '')}"
        )
    print(run_dir / "report.md")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    import json

    run_dir = Path(args.run_dir)
    for d in sorted((run_dir / "stages").glob("*/done.json")):
        done = json.loads(d.read_text())
        summary = done["result"].get("summary", "")
        print(f"{d.parent.name:14} {done['seconds']:8.1f} s  {summary}")
    return 0


def cmd_publish(args: argparse.Namespace) -> int:
    from beliefnav_core.paths import data_root
    from beliefnav_map.publish import publish

    store = Path(args.store) if args.store else data_root() / "maps"
    version, d = publish(Path(args.run_dir), store, args.building, args.label)
    print(f"published {version} to {d}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="beliefnav-map", description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("validate", help="check capture sessions before mapping")
    v.add_argument("sessions", nargs="+", type=Path, help="session folders")
    v.add_argument("--out", help="report folder (default: SESSION/validation)")
    v.set_defaults(func=cmd_validate)
    r = sub.add_parser("run", help="run the pipeline, reusing cached stages")
    r.add_argument(
        "sessions", nargs="+", type=Path, help="session folders, or video files"
    )
    r.add_argument("--floor", type=int, help="the floor a video was recorded on")
    r.add_argument(
        "--name", default="dev", help="run name under $BELIEFNAV_DATA/mapping_runs"
    )
    r.add_argument("--out", help="run folder (overrides --name)")
    r.add_argument(
        "--config",
        help='JSON file of config changes per stage, {"pairs": {"field": value}}',
    )
    r.add_argument("--until", help="stop after this stage")
    r.add_argument("--force", action="append", help="rerun this stage even if cached")
    r.set_defaults(func=cmd_run)
    st = sub.add_parser("status", help="show the stages done in a run folder")
    st.add_argument("run_dir")
    st.set_defaults(func=cmd_status)
    pb = sub.add_parser("publish", help="publish a finished run as a map version")
    pb.add_argument("run_dir")
    pb.add_argument("--building", required=True, help="building id, e.g. bmsce_pj")
    pb.add_argument("--label", required=True, help="version label, e.g. v1")
    pb.add_argument("--store", help="map store (default: $BELIEFNAV_DATA/maps)")
    pb.set_defaults(func=cmd_publish)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
