"""Config base class and the stable config hash.

The hash is defined on a canonical text form that Python and Kotlin both
produce byte for byte (``ConfigHash.kt``):
- objects: ``{"key":value,...}`` with keys sorted by code point;
- lists and tuples: ``[value,...]``;
- floats: ``f`` followed by the 16 lowercase hex digits of their IEEE 754 bits,
  so no decimal formatting question arises;
- integers: decimal; booleans: ``true``/``false``; null: ``null``;
- strings: JSON with ASCII escapes (configs hold ASCII only).
The hash is the SHA-256 of the UTF-8 bytes, in lowercase hex.
"""

from __future__ import annotations

import hashlib
import json
import struct
from pathlib import Path
from typing import Any, Self

from pydantic import BaseModel, ConfigDict


def _canonical(value: Any) -> str:
    if isinstance(value, BaseModel):
        return _canonical(value.model_dump(mode="python"))
    if isinstance(value, dict):
        items = sorted(value.items())
        return (
            "{" + ",".join(f"{json.dumps(k)}:{_canonical(v)}" for k, v in items) + "}"
        )
    if isinstance(value, list | tuple):
        return "[" + ",".join(_canonical(v) for v in value) + "]"
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return "f" + struct.pack(">d", value).hex()
    if isinstance(value, str):
        if not value.isascii():
            raise ValueError(f"config strings must be ASCII: {value!r}")
        return json.dumps(value)
    raise TypeError(f"cannot hash a {type(value).__name__}")


def canonical_text(value: Any) -> str:
    return _canonical(value)


def canonical_hash(value: Any) -> str:
    return hashlib.sha256(canonical_text(value).encode("utf-8")).hexdigest()


class Config(BaseModel):
    """Base of every component config: immutable, no unknown fields."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    def config_hash(self) -> str:
        return canonical_hash(self)

    def to_json(self) -> str:
        return json.dumps(self.model_dump(mode="json"), indent=2, sort_keys=True) + "\n"

    @classmethod
    def from_json(cls, text: str) -> Self:
        return cls.model_validate_json(text)

    def save(self, path: Path) -> None:
        path.write_text(self.to_json(), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> Self:
        return cls.from_json(path.read_text(encoding="utf-8"))
