package org.beliefnav.app.study

import org.beliefnav.contracts.ContractJson
import org.beliefnav.contracts.SCHEMA_VERSION
import org.beliefnav.contracts.eventlog.EventLog
import org.beliefnav.contracts.eventlog.SessionEnd
import org.beliefnav.contracts.eventlog.SessionMode
import org.beliefnav.contracts.eventlog.SessionStart
import org.beliefnav.contracts.study.Consent
import org.beliefnav.contracts.study.StudyCondition
import org.beliefnav.contracts.study.StudySession
import org.beliefnav.contracts.study.StudyTask
import org.beliefnav.contracts.study.TaskOutcome
import java.io.Closeable
import java.io.File
import java.security.SecureRandom
import java.time.Instant

/**
 * One study session (docs/06 6.6): study.json with the participant code,
 * the locked condition, consent and tasks, next to an event log in STUDY
 * mode. Created only after consent. Nothing personal is stored: the code
 * links to a person only on paper. Completed in Step 14 (guidance events,
 * export).
 */
class StudyLog(
    root: File,
    val sessionId: String,
    participantId: String,
    condition: StudyCondition,
    consentVersion: String,
    consentAt: Instant,
    device: String,
    appVersion: String,
    private val clockNs: () -> Long,
    private val now: () -> Instant = Instant::now,
) : Closeable {
    val dir = File(root, "study_$sessionId").apply { mkdirs() }
    private val events = File(dir, EVENTS).bufferedWriter()
    private var session =
        StudySession(
            sessionId = sessionId,
            participantId = participantId,
            condition = condition,
            consent = Consent(consentVersion, consentAt.toString()),
            device = device,
            appVersion = appVersion,
            startedAt = now().toString(),
            tasks = emptyList(),
        )

    init {
        event(SessionStart(clockNs(), SCHEMA_VERSION, sessionId, SessionMode.STUDY, device, appVersion))
        save()
    }

    val tasks: List<StudyTask> get() = session.tasks

    fun startTask(taskId: String) {
        session = session.copy(tasks = session.tasks + StudyTask(taskId, now().toString(), clockNs()))
        save()
    }

    fun endTask(outcome: TaskOutcome) {
        val last = session.tasks.lastOrNull()?.takeIf { it.endedAt == null } ?: return
        session =
            session.copy(tasks = session.tasks.dropLast(1) + last.copy(endedAt = now().toString(), tEndNs = clockNs(), outcome = outcome))
        save()
    }

    /** Ends the session; an unfinished task is marked STOPPED. */
    fun end(reason: String) {
        endTask(TaskOutcome.STOPPED)
        event(SessionEnd(clockNs(), reason))
        session = session.copy(endedAt = now().toString())
        save()
        close()
    }

    private fun event(e: org.beliefnav.contracts.eventlog.Event) {
        events.write(EventLog.formatLine(e))
        events.write("\n")
        events.flush()
    }

    private fun save() = File(dir, STUDY).writeText(ContractJson.encodeToString(StudySession.serializer(), session))

    override fun close() = events.close()

    companion object {
        const val STUDY = "study.json"
        const val EVENTS = "events.jsonl"
        private const val CODE_CHARS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
        private const val CODE_LENGTH = 4

        /** A random participant code such as P-7K2Q (no 0, O, 1 or I, which read alike). */
        fun participantCode(random: SecureRandom = SecureRandom()): String =
            "P-" + (1..CODE_LENGTH).map { CODE_CHARS[random.nextInt(CODE_CHARS.length)] }.joinToString("")
    }
}
