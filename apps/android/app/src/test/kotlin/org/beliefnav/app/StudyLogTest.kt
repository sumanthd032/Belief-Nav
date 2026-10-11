package org.beliefnav.app

import org.beliefnav.app.study.StudyLog
import org.beliefnav.contracts.ContractJson
import org.beliefnav.contracts.eventlog.EventLog
import org.beliefnav.contracts.eventlog.SessionEnd
import org.beliefnav.contracts.eventlog.SessionMode
import org.beliefnav.contracts.eventlog.SessionStart
import org.beliefnav.contracts.study.StudyCondition
import org.beliefnav.contracts.study.StudySession
import org.beliefnav.contracts.study.TaskOutcome
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test
import org.junit.jupiter.api.io.TempDir
import java.io.File
import java.time.Instant

class StudyLogTest {
    @TempDir
    lateinit var tmp: File

    @Test
    fun aSessionWritesStudyJsonAndAValidEventLog() {
        var t = 1_000L
        val log =
            StudyLog(
                tmp,
                "s1",
                "P-7K2Q",
                StudyCondition.FULL,
                "draft-0",
                Instant.parse("2026-10-11T09:30:00Z"),
                "SM-A566E",
                "0.1.0",
                clockNs = { t++ },
                now = { Instant.parse("2026-10-11T09:31:00Z") },
            )
        log.startTask("T1")
        log.endTask(TaskOutcome.COMPLETED)
        log.startTask("T2")
        log.end("experimenter")
        val s = ContractJson.decodeFromString(StudySession.serializer(), File(log.dir, StudyLog.STUDY).readText())
        assertEquals(listOf(TaskOutcome.COMPLETED, TaskOutcome.STOPPED), s.tasks.map { it.outcome })
        assertEquals("2026-10-11T09:31:00Z", s.endedAt)
        val events = EventLog.parse(File(log.dir, StudyLog.EVENTS).readText())
        assertEquals(SessionMode.STUDY, (events.first() as SessionStart).mode)
        assertTrue(events.last() is SessionEnd)
    }

    @Test
    fun participantCodesMatchTheContract() {
        repeat(50) { assertTrue(Regex("^P-[A-Z0-9]{4}$").matches(StudyLog.participantCode())) }
    }
}
