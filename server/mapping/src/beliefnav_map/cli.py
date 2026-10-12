"""``beliefnav-map``: the mapping pipeline's command line (docs/08, Step 7)."""

from __future__ import annotations

import argparse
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
    from beliefnav_map.pipeline import default_run_dir
    from beliefnav_map.stages import pipeline

    run_dir = Path(args.out) if args.out else default_run_dir(args.name)
    outcomes = pipeline().run(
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="beliefnav-map", description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("validate", help="check capture sessions before mapping")
    v.add_argument("sessions", nargs="+", type=Path, help="session folders")
    v.add_argument("--out", help="report folder (default: SESSION/validation)")
    v.set_defaults(func=cmd_validate)
    r = sub.add_parser("run", help="run the pipeline, reusing cached stages")
    r.add_argument("sessions", nargs="+", type=Path, help="session folders")
    r.add_argument(
        "--name", default="dev", help="run name under $BELIEFNAV_DATA/mapping_runs"
    )
    r.add_argument("--out", help="run folder (overrides --name)")
    r.add_argument("--until", help="stop after this stage")
    r.add_argument("--force", action="append", help="rerun this stage even if cached")
    r.set_defaults(func=cmd_run)
    st = sub.add_parser("status", help="show the stages done in a run folder")
    st.add_argument("run_dir")
    st.set_defaults(func=cmd_status)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
