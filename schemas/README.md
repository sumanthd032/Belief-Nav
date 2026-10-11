# Schemas

JSON Schemas (draft 2020-12) of every data contract, generated from the Pydantic models in `server/beliefnav_core/src/beliefnav_core/schemas/`. Do not edit them by hand: change the models and run, from `server/`:

```
uv run python -m beliefnav_core.schemas.export
```

The same command rewrites the example payloads in `fixtures/payloads/`. Python tests fail when the committed files are stale, and Kotlin tests (`core-contracts`) check that the Kotlin models read and write every payload unchanged.

| Folder | Contracts |
|---|---|
| `api/v1/` | `LocalizeMeta`, `LocalizeResponse`, `NeedRequest`, `NeedResponse`, `VerifyMeta`, `VerifyResponse`, `MapVersionConflict` (HTTP 409 body), `HealthResponse`; `openapi.json`, the OpenAPI document of the server (`uv run python -m beliefnav_api.openapi`) |
| `belief/v1/` | `BeliefSummary` |
| `map/v1/` | `NavGraph`, `SceneGraph`, `TextAnchorSet`, `ViewSignatureSet`, `FloorRaster`, `PublicPlaceSet`, `ClientCalibration`, `MapManifest`, `BundleManifest`, `WifiFingerprintSet` |
| `eventlog/v1/` | `Event`, one line of a JSON-lines event log (16 event types, told apart by `type`, including the `decision` trace of the decision layer) |

**Versions.** All v1 contracts are at version 1.1.0 (`x-schema-version` in each file). A breaking change bumps the major version and a new `v2/` folder; both languages change in the same commit (`ARCHITECTURE.md §7.5`).

**JSON style.** snake_case keys (frame-named matrices keep their spec names, such as `T_A_Cgl`), upper-case enum strings, matrices flattened row by row, optional fields left out when empty, fields with defaults always written, unknown fields rejected.
