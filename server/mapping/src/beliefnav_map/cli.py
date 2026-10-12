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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="beliefnav-map", description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("validate", help="check capture sessions before mapping")
    v.add_argument("sessions", nargs="+", type=Path, help="session folders")
    v.add_argument("--out", help="report folder (default: SESSION/validation)")
    v.set_defaults(func=cmd_validate)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
