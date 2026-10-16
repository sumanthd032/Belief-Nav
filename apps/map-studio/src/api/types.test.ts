import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

// The hand-written types must keep the API's field names.
const openapi = JSON.parse(
  readFileSync(
    resolve(process.cwd(), "../../schemas/api/v1/openapi.json"),
    "utf-8",
  ),
);
const fields = (name: string) =>
  Object.keys(openapi.components.schemas[name].properties).sort();

describe("Studio API types", () => {
  it.each([
    ["LoginResponse", ["must_change", "role", "token", "user"]],
    ["Me", ["can", "must_change", "role", "user"]],
    [
      "VersionInfo",
      [
        "bundle_bytes",
        "bundle_sha256",
        "created_at",
        "current",
        "draft",
        "floors",
        "map_version",
        "published_by",
      ],
    ],
    ["BuildingSummary", ["building_id", "current", "versions"]],
    [
      "DraftInfo",
      [
        "base_version",
        "building_id",
        "created_at",
        "created_by",
        "edits",
        "id",
        "published_version",
        "status",
        "updated_at",
      ],
    ],
  ])("%s matches the OpenAPI document", (name, expected) => {
    expect(fields(name)).toEqual(expected);
  });
});
