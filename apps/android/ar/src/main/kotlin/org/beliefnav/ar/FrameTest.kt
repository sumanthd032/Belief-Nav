package org.beliefnav.ar

import com.google.ar.core.Frame

/** A device test stepped once per camera frame on the GL thread (T1, T2, T3). */
interface FrameTest {
    /** True once the test has handed over its result; the renderer then drops it. */
    val done: Boolean

    /** Phase and progress for the pose display. */
    val status: String

    fun onFrame(
        frame: Frame,
        readback: TextureReadback,
        record: FrameRecord,
    )
}
