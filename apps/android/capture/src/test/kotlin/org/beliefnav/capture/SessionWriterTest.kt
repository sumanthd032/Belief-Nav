package org.beliefnav.capture

import org.beliefnav.contracts.ContractJson
import org.beliefnav.contracts.api.Intrinsics
import org.beliefnav.contracts.capture.Annotation
import org.beliefnav.contracts.capture.AnnotationKind
import org.beliefnav.contracts.capture.CaptureFrame
import org.beliefnav.contracts.capture.ClockSample
import org.beliefnav.contracts.capture.TrackingState
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Test
import org.junit.jupiter.api.io.TempDir
import java.io.File

class SessionWriterTest {
    @TempDir
    lateinit var tmp: File

    @Test
    fun everyStreamReadsBackWithTheContracts() {
        val dir = File(tmp, "session_x")
        val k = Intrinsics(1317.0, 1318.6, 972.8, 554.3, 1920, 1080)
        val pose = List(16) { if (it % 5 == 0) 1.0 else 0.0 }
        val frame = CaptureFrame(1_000, pose, TrackingState.TRACKING, null, k, k, "1000.jpg", "1000")
        SessionWriter(dir).use { w ->
            w.frame(frame)
            w.frame(frame.copy(tNs = 1_033, tracking = TrackingState.PAUSED, failure = "INSUFFICIENT_FEATURES", image = null))
            w.annotation(Annotation(1_000, AnnotationKind.FLOOR, floor = 5))
            w.clock(ClockSample(5_000, 4_000, 1_000))
            w.imu('G', 77, 0.1f, -0.2f, 9.8f)
            w.image("1000.jpg", byteArrayOf(1, 2, 3))
        }
        val frames = File(dir, "frames.jsonl").readLines().map { ContractJson.decodeFromString(CaptureFrame.serializer(), it) }
        assertEquals(listOf(1_000L, 1_033L), frames.map { it.tNs })
        assertEquals(frame, frames[0])
        assertEquals(5, ContractJson.decodeFromString(Annotation.serializer(), File(dir, "annotations.jsonl").readText().trim()).floor)
        assertEquals(1_000L, ContractJson.decodeFromString(ClockSample.serializer(), File(dir, "clock.jsonl").readText().trim()).arcoreNs)
        assertEquals(listOf("sensor,t_boot_ns,x,y,z", "G,77,0.1,-0.2,9.8"), File(dir, "imu.csv").readLines())
        assertEquals(3L, File(dir, "images/1000.jpg").length())
    }

    @Test
    fun writesAfterCloseAreDropped() {
        val w = SessionWriter(File(tmp, "s"))
        w.close()
        w.clock(ClockSample(1, 2))
        assertEquals("", File(tmp, "s/clock.jsonl").readText())
    }
}
