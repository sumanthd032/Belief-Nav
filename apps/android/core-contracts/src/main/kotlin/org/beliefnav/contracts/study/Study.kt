package org.beliefnav.contracts.study

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

// Study sessions (docs/06 §6.6), mirroring beliefnav_core.schemas.study:
// study.json next to the session's event log.

/** Version of the study contracts, separate from the API and map contracts (as capture, D-0069). */
const val STUDY_SCHEMA_VERSION: String = "1.0.0"

/** Locked by the experimenter; never shown to the participant. */
@Serializable
enum class StudyCondition { BASELINE, AR_ONLY, FULL }

@Serializable
enum class TaskOutcome { COMPLETED, GAVE_UP, STOPPED }

@Serializable
data class Consent(
    @SerialName("text_version") val textVersion: String,
    @SerialName("given_at") val givenAt: String,
)

@Serializable
data class StudyTask(
    @SerialName("task_id") val taskId: String,
    @SerialName("started_at") val startedAt: String,
    @SerialName("t_start_ns") val tStartNs: Long,
    @SerialName("ended_at") val endedAt: String? = null,
    @SerialName("t_end_ns") val tEndNs: Long? = null,
    val outcome: TaskOutcome? = null,
)

@Serializable
data class StudySession(
    @SerialName("schema_version") val schemaVersion: String = STUDY_SCHEMA_VERSION,
    @SerialName("session_id") val sessionId: String,
    /** A random code such as P-7K2Q; the code-to-person sheet is paper only. */
    @SerialName("participant_id") val participantId: String,
    val condition: StudyCondition,
    val consent: Consent,
    val device: String,
    @SerialName("app_version") val appVersion: String,
    @SerialName("started_at") val startedAt: String,
    @SerialName("ended_at") val endedAt: String? = null,
    val tasks: List<StudyTask>,
)
