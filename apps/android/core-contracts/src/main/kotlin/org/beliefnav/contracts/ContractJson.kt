package org.beliefnav.contracts

import kotlinx.serialization.json.Json

/** Semantic version of the v1 contracts (`beliefnav_core.schemas.common.SCHEMA_VERSION`). */
const val SCHEMA_VERSION: String = "1.0.0"

/**
 * JSON settings for every contract, matching the Python side
 * (`beliefnav_core/schemas/common.py`): fields with defaults are always
 * written, absent optional fields are left out, unknown fields are rejected,
 * and event types are told apart by the `type` field. Matrices are flat lists,
 * row by row.
 */
val ContractJson: Json =
    Json {
        encodeDefaults = true
        explicitNulls = false
        ignoreUnknownKeys = false
        classDiscriminator = "type"
    }
