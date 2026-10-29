package org.beliefnav.ar

import org.beliefnav.frames.Se3

/** One camera frame without its image: what a query needs to pair with it (docs/06 6.1). */
data class FrameRecord(
    val tNs: Long,
    /** T_{A<-C_gl}. */
    val arFromCamGl: Se3,
    val tracking: Boolean,
    val image: Intrinsics,
    val texture: Intrinsics,
    /** ARCore TrackingFailureReason name (NONE while tracking). */
    val failure: String = NO_FAILURE,
) {
    companion object {
        const val NO_FAILURE = "NONE"
    }
}

/**
 * The last few seconds of frame records. A query image is paired with the
 * record of its own timestamp, never with the current pose (CONTRIBUTING.md
 * rule 2). Written on the GL thread, read anywhere.
 */
class FrameRing(
    private val capacity: Int,
) {
    private val items = arrayOfNulls<FrameRecord>(capacity)
    private var next = 0
    private var count = 0

    init {
        require(capacity > 0) { "capacity must be positive" }
    }

    /** Adds a record; the same timestamp twice (no new camera frame) is kept once. */
    @Synchronized
    fun push(r: FrameRecord) {
        if (count > 0 && items[(next - 1 + capacity) % capacity]?.tNs == r.tNs) return
        items[next] = r
        next = (next + 1) % capacity
        if (count < capacity) count++
    }

    /** The record with exactly this timestamp, or null when it has left the ring. */
    @Synchronized
    fun at(tNs: Long): FrameRecord? {
        for (i in 1..count) {
            val r = items[(next - i + capacity) % capacity]
            if (r?.tNs == tNs) return r
        }
        return null
    }

    @Synchronized
    fun latest(): FrameRecord? = if (count == 0) null else items[(next - 1 + capacity) % capacity]

    @Synchronized
    fun size(): Int = count
}
