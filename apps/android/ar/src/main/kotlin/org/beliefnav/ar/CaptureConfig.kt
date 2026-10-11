package org.beliefnav.ar

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

/** Capture paths and the T2 test (docs/06 6.1 and 6.2, docs/17 T2). */
@Serializable
data class CaptureConfig(
    /** Seconds of frame records kept for pairing images with poses. */
    @SerialName("ring_seconds") val ringSeconds: Double = 3.0,
    /** Long side of routine query images (VGA). */
    @SerialName("routine_long_side") val routineLongSide: Int = 640,
    @SerialName("routine_jpeg_quality") val routineJpegQuality: Int = 85,
    /** Long side of high-resolution query images (docs/06 6.2). */
    @SerialName("high_res_long_side") val highResLongSide: Int = 1600,
    @SerialName("high_res_jpeg_quality") val highResJpegQuality: Int = 90,
    /** Pixel buffers for the asynchronous readback: one is filled while the other is read. */
    @SerialName("pixel_buffers") val pixelBuffers: Int = 2,
    /** T2: frames measured before any capture, and captures per path. */
    @SerialName("t2_baseline_frames") val t2BaselineFrames: Int = 90,
    @SerialName("t2_captures") val t2Captures: Int = 30,
    @SerialName("t2_spacing_frames") val t2SpacingFrames: Int = 10,
    /** A frame interval this many times the nominal one counts as a dropped frame. */
    @SerialName("t2_drop_factor") val t2DropFactor: Double = 1.5,
    /** Thumbnail size for the orientation check of the readback against the CPU image. */
    @SerialName("t2_thumb_width") val t2ThumbWidth: Int = 32,
    @SerialName("t2_thumb_height") val t2ThumbHeight: Int = 18,
    /** T2 pass criteria (docs/17 section 6). */
    @SerialName("t2_routine_max_ms") val t2RoutineMaxMs: Double = 20.0,
    @SerialName("t2_readback_max_ms") val t2ReadbackMaxMs: Double = 30.0,
    /** Readback may add at most this share of dropped frames over the baseline. */
    @SerialName("t2_extra_drop_share") val t2ExtraDropShare: Double = 0.01,
    /** Thumbnail correlation above which the readback counts as upright. */
    @SerialName("t2_min_orientation_correlation") val t2MinOrientationCorrelation: Double = 0.9,
)
