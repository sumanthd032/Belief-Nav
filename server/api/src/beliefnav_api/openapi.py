"""Write the OpenAPI document to ``schemas/api/v1/openapi.json``.

Run from ``server/``:  uv run python -m beliefnav_api.openapi
"""

from __future__ import annotations

import json
from pathlib import Path

from beliefnav_api.app import create_app
from beliefnav_core.paths import schemas_dir


def path() -> Path:
    return schemas_dir() / "api" / "v1" / "openapi.json"


def rendered() -> str:
    return json.dumps(create_app().openapi(), indent=2, sort_keys=True) + "\n"


def main() -> None:
    path().write_text(rendered(), encoding="utf-8")
    print(path())


if __name__ == "__main__":
    main()
