"""Shared types of the data contracts.

JSON style for every contract (Python and Kotlin follow it):
- keys in snake_case, except frame-named matrices that keep the spec names
  (``T_A_Cgl``, ``T_M_Ccv``, ``T_M_A``) and ``L_mean``;
- enums as upper-case strings;
- matrices flattened row by row (a 4x4 is 16 numbers, a 6x6 is 36);
- optional fields are left out when they have no value (never ``null``);
- fields with defaults are always written;
- unknown fields are rejected: both sides change in the same commit
  (ARCHITECTURE.md §7.5).
"""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

# Semantic version of the v1 contracts (schemas/<family>/v1/).
SCHEMA_VERSION = "1.0.0"


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    def to_json_dict(self) -> dict:
        return self.model_dump(mode="json", exclude_none=True)


Mat4 = Annotated[
    list[float],
    Field(min_length=16, max_length=16, description="4x4 matrix, row by row"),
]
Mat6 = Annotated[
    list[float],
    Field(min_length=36, max_length=36, description="6x6 matrix, row by row"),
]
Vec3 = Annotated[list[float], Field(min_length=3, max_length=3)]
Box = Annotated[
    list[float],
    Field(min_length=4, max_length=4, description="x0, y0, x1, y1 in pixels"),
]
Probability = Annotated[float, Field(ge=0.0, le=1.0)]
NonNegative = Annotated[float, Field(ge=0.0)]
Id = Annotated[str, Field(min_length=1)]
MapVersion = Annotated[
    str, Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9._-]+$")
]
SchemaVersion = Annotated[str, Field(pattern=r"^\d+\.\d+\.\d+$")]
Sha256 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
