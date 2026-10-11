"""Export the JSON Schemas to ``schemas/`` and the example payloads to
``fixtures/payloads/``.

Run from ``server/``:  uv run python -m beliefnav_core.schemas.export
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from beliefnav_core.paths import fixtures_dir, schemas_dir
from beliefnav_core.schemas import REGISTRY, SCHEMA_VERSION
from beliefnav_core.schemas.capture import CAPTURE_SCHEMA_VERSION
from beliefnav_core.schemas.eventlog import dump_event
from beliefnav_core.schemas.examples import EVENT_LOG, EXAMPLES
from beliefnav_core.schemas.study import STUDY_SCHEMA_VERSION

DRAFT = "https://json-schema.org/draft/2020-12/schema"
MAJOR = "v" + SCHEMA_VERSION.split(".")[0]
# Families whose version is their own (see capture.py and study.py).
FAMILY_VERSIONS = {"capture": CAPTURE_SCHEMA_VERSION, "study": STUDY_SCHEMA_VERSION}


def schema_document(family: str, name: str) -> dict[str, Any]:
    model = REGISTRY[family][name]
    doc = model.model_json_schema()
    return {
        "$schema": DRAFT,
        "$id": f"urn:beliefnav:schemas:{family}:{MAJOR}:{name}",
        "x-schema-version": FAMILY_VERSIONS.get(family, SCHEMA_VERSION),
        **doc,
    }


def schema_path(root: Path, family: str, name: str) -> Path:
    return root / family / MAJOR / f"{name}.schema.json"


def rendered_schemas(root: Path) -> dict[Path, str]:
    return {
        schema_path(root, family, name): json.dumps(
            schema_document(family, name), indent=2
        )
        + "\n"
        for family, models in REGISTRY.items()
        for name in models
    }


def rendered_payloads(root: Path) -> dict[Path, str]:
    """Example payloads plus an index that tells Kotlin which model each is."""
    files: dict[Path, str] = {}
    index = []
    for (family, name, example), instance in EXAMPLES.items():
        rel = f"{family}/{name}.{example}.json"
        files[root / rel] = json.dumps(instance.to_json_dict(), indent=2) + "\n"
        index.append({"file": rel, "family": family, "model": name})
    log_rel = "eventlog/session.jsonl"
    files[root / log_rel] = "".join(dump_event(e) + "\n" for e in EVENT_LOG)
    index.append({"file": log_rel, "family": "eventlog", "model": "Event"})
    doc = {"schema_version": SCHEMA_VERSION, "payloads": index}
    files[root / "index.json"] = json.dumps(doc, indent=2) + "\n"
    return files


def write_all(schemas_root: Path, payloads_root: Path) -> list[Path]:
    written = []
    for path, text in {
        **rendered_schemas(schemas_root),
        **rendered_payloads(payloads_root),
    }.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        written.append(path)
    return written


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--schemas", type=Path, default=schemas_dir())
    parser.add_argument("--payloads", type=Path, default=fixtures_dir() / "payloads")
    args = parser.parse_args()
    for path in write_all(args.schemas, args.payloads):
        print(path)


if __name__ == "__main__":
    main()
