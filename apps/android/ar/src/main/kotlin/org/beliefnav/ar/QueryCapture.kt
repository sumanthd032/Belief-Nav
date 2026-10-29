package org.beliefnav.ar

import com.google.ar.core.Frame
import com.google.ar.core.exceptions.NotYetAvailableException
import kotlin.math.max

/**
 * Routine query images (docs/06 6.1): the CPU image of one frame, copied on
 * the GL thread so ARCore gets it back at once, then scaled to
 * [CaptureConfig.routineLongSide] and encoded on the frame worker with the
 * intrinsics of the encoded size. Images stay in memory (CONTRIBUTING.md rule 7).
 */
class QueryCapture(
    private val cfg: CaptureConfig,
) {
    class Encoded(
        val jpeg: ByteArray,
        val intrinsics: Intrinsics,
        val encodeMs: Double,
    )

    /** GL thread: the frame's CPU image planes, or null when ARCore has none yet. */
    fun grab(frame: Frame): YuvPlanes? =
        try {
            frame.acquireCameraImage().use { it.copyPlanes(frame.timestamp) }
        } catch (_: NotYetAvailableException) {
            null
        }

    /** Worker: the JPEG of [planes] and [image] (the CPU-image intrinsics) at the JPEG's size. */
    fun encode(
        planes: YuvPlanes,
        image: Intrinsics,
    ): Encoded {
        val t0 = System.nanoTime()
        val k = scaleFactor(max(planes.width, planes.height), cfg.routineLongSide)
        val nv = planes.toNv21(k)
        val jpeg = Jpeg.fromNv21(nv, cfg.routineJpegQuality)
        val ms = (System.nanoTime() - t0) / NS_PER_MS
        val s = planes.width.toDouble() / image.width / k
        return Encoded(jpeg, image.scaled(s, nv.width, nv.height), ms)
    }

    private companion object {
        const val NS_PER_MS = 1e6
    }
}
