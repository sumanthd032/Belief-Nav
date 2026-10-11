package org.beliefnav.capture

import kotlinx.serialization.KSerializer
import org.beliefnav.contracts.ContractJson
import org.beliefnav.contracts.capture.Annotation
import org.beliefnav.contracts.capture.CaptureFrame
import org.beliefnav.contracts.capture.CaptureSession
import org.beliefnav.contracts.capture.CaptureSummary
import org.beliefnav.contracts.capture.ClockSample
import org.beliefnav.contracts.capture.DeviceSample
import org.beliefnav.contracts.capture.WifiScan
import java.io.BufferedWriter
import java.io.Closeable
import java.io.File

/**
 * Writes one capture session folder in the layout of the capture contracts
 * (beliefnav_core.schemas.capture, D-0069). Each stream has its own lock, so
 * the GL thread, the sensor thread, the Wi-Fi receiver and the encoder can
 * write at the same time.
 */
class SessionWriter(
    val dir: File,
) : Closeable {
    private val images = File(dir, IMAGES).apply { mkdirs() }
    private val depth = File(dir, DEPTH).apply { mkdirs() }
    private val frames = open("frames.jsonl")
    private val wifi = open("wifi.jsonl")
    private val annotations = open("annotations.jsonl")
    private val clock = open("clock.jsonl")
    private val device = open("device.jsonl")
    private val imu = open("imu.csv").apply { write(IMU_HEADER) }
    private val line = StringBuilder()

    // A frame can still arrive while the session stops; writes after close are dropped.
    @Volatile
    private var closed = false

    private fun open(name: String): BufferedWriter = File(dir, name).bufferedWriter(bufferSize = BUFFER)

    fun session(s: CaptureSession) = File(dir, "session.json").writeText(ContractJson.encodeToString(CaptureSession.serializer(), s))

    fun summary(s: CaptureSummary) = File(dir, "summary.json").writeText(ContractJson.encodeToString(CaptureSummary.serializer(), s))

    fun frame(f: CaptureFrame) = frameLine(ContractJson.encodeToString(CaptureFrame.serializer(), f))

    /** A frame already encoded as one JSON line. */
    fun frameLine(json: String) =
        synchronized(frames) {
            if (closed) return
            frames.write(json)
            frames.write("\n")
        }

    fun wifi(w: WifiScan) = append(wifi, WifiScan.serializer(), w)

    fun annotation(a: Annotation) = append(annotations, Annotation.serializer(), a)

    fun clock(c: ClockSample) = append(clock, ClockSample.serializer(), c)

    fun device(d: DeviceSample) = append(device, DeviceSample.serializer(), d)

    /** One IMU sample; called from the sensor thread only. */
    fun imu(
        sensor: Char,
        tBootNs: Long,
        x: Float,
        y: Float,
        z: Float,
    ) = synchronized(imu) {
        if (closed) return
        line.setLength(0)
        line
            .append(sensor)
            .append(',')
            .append(tBootNs)
            .append(',')
            .append(x)
            .append(',')
            .append(y)
            .append(',')
            .append(z)
            .append('\n')
        imu.write(line.toString())
    }

    fun image(
        name: String,
        bytes: ByteArray,
    ) = File(images, name).writeBytes(bytes)

    fun depth(
        name: String,
        bytes: ByteArray,
    ) = File(depth, name).writeBytes(bytes)

    private fun <T> append(
        w: BufferedWriter,
        serializer: KSerializer<T>,
        value: T,
    ) = synchronized(w) {
        if (closed) return
        w.write(ContractJson.encodeToString(serializer, value))
        w.write("\n")
    }

    /** Total size of the folder in bytes. */
    fun bytes(): Long = dir.walkTopDown().filter { it.isFile }.sumOf { it.length() }

    override fun close() {
        for (w in listOf(frames, wifi, annotations, clock, device, imu)) {
            synchronized(w) {
                closed = true
                w.close()
            }
        }
    }

    companion object {
        const val IMAGES = "images"
        const val DEPTH = "depth"
        const val IMU_HEADER = "sensor,t_boot_ns,x,y,z\n"
        private const val BUFFER = 1 shl 16
    }
}
