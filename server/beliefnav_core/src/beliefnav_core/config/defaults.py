"""Write ``fixtures/config/defaults.json``: every component's defaults and hash.

Kotlin tests read this file to check that their config mirrors have the same
fields, defaults and hashes.

Run from ``server/``:  uv run python -m beliefnav_core.config.defaults
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from beliefnav_core.config.components import COMPONENTS, PHONE_COMPONENTS
from beliefnav_core.paths import fixtures_dir

FORMAT = "beliefnav-config-defaults"
FORMAT_VERSION = 1


def defaults_document() -> dict[str, Any]:
    configs = {name: cls() for name, cls in COMPONENTS.items()}
    return {
        "format": FORMAT,
        "version": FORMAT_VERSION,
        "phone_components": sorted(PHONE_COMPONENTS),
        "components": {name: c.model_dump(mode="json") for name, c in configs.items()},
        "hashes": {name: c.config_hash() for name, c in configs.items()},
    }


def render() -> str:
    return json.dumps(defaults_document(), indent=2) + "\n"


def default_path() -> Path:
    return fixtures_dir() / "config" / "defaults.json"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=default_path())
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(render(), encoding="utf-8")
    print(args.out)


if __name__ == "__main__":
    main()
