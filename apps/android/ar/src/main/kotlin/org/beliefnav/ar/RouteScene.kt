package org.beliefnav.ar

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import org.beliefnav.frames.Se3
import org.beliefnav.frames.Vec3

/** Sizes of the AR route (docs/06 §6.4, UX.md 7); the low-vision values apply in that mode. */
@Serializable
data class RouteStyle(
    /** The ribbon floats this far above the walking surface. */
    @SerialName("lift_m") val liftM: Double = 0.05,
    @SerialName("width_m") val widthM: Double = 0.35,
    @SerialName("low_vision_width_m") val lowVisionWidthM: Double = 0.5,
    /** Widest ribbon, reached at the commit limit of the position error. */
    @SerialName("max_width_m") val maxWidthM: Double = 0.9,
    /** Least opacity, also at the commit limit; a sure position draws fully opaque. */
    @SerialName("min_opacity") val minOpacity: Double = 0.35,
    /** Opacity factor while the alignment re-aligns (UX.md 6: the ribbon fades, then returns). */
    @SerialName("realign_opacity") val realignOpacity: Double = 0.4,
    @SerialName("arrow_spacing_m") val arrowSpacingM: Double = 2.0,
    /** Share of each arrow period the arrow stripe takes (0.16 m at 2 m). */
    @SerialName("arrow_share") val arrowShare: Double = 0.08,
    /** Share of the ribbon's half width drawn as its edge. */
    @SerialName("edge_share") val edgeShare: Double = 0.2,
    /** The ribbon fades out between these distances from the camera. */
    @SerialName("fade_start_m") val fadeStartM: Double = 20.0,
    @SerialName("fade_end_m") val fadeEndM: Double = 25.0,
    @SerialName("turn_arrow_m") val turnArrowM: Double = 0.6,
    @SerialName("low_vision_turn_arrow_m") val lowVisionTurnArrowM: Double = 0.9,
    /** Height of the turn arrow's centre above the walking surface. */
    @SerialName("turn_arrow_centre_m") val turnArrowCentreM: Double = 1.0,
    /** Gap between the top of the turn arrow and its distance label. */
    @SerialName("label_gap_m") val labelGapM: Double = 0.15,
    /** Camera height above the floor for cues drawn in ARCore's world (no map floor there). */
    @SerialName("eye_height_m") val eyeHeightM: Double = 1.35,
    @SerialName("near_m") val nearM: Double = 0.1,
    @SerialName("far_m") val farM: Double = 60.0,
)

/** How a path is drawn: the world-locked route ribbon, or the user-anchored prefix chevrons. */
enum class PathKind { RIBBON, CHEVRONS }

/** The turn arrow at the next decision node, standing upright and facing the person walking up to it. */
data class TurnMark(
    /** Centre of the arrow, in the scene's frame. */
    val at: Vec3,
    /** Horizontal walking direction into the node. */
    val incoming: Vec3,
    val left: Boolean,
    val heightM: Double,
    /** Walking distance to the node, for the label; null hides it. */
    val distanceM: Int?,
    /** Where the label sits, in the scene's frame. */
    val labelAt: Vec3,
)

/**
 * What the AR layer draws for one guidance decision (docs/06 §6.4). The
 * geometry lives in one frame G that [arFromScene] places in ARCore's world:
 * T_{A<-M}, the inverse of the drawn alignment, for the route ribbon, or the
 * identity for cues anchored to the person in ARCore's world.
 */
data class RouteScene(
    val arFromScene: Se3,
    /** Path points at floor level plus the lift, in G. */
    val path: List<Vec3>,
    val kind: PathKind,
    val widthM: Double,
    val opacity: Double,
    /** ARGB colours: fill and edge of the ribbon, or the chevrons. */
    val fill: Int,
    val edge: Int,
    val turn: TurnMark? = null,
)

/** A label's place on the view, 0 to 1 from the top left, with the distance it shows. */
data class ScreenLabel(
    val x: Float,
    val y: Float,
    val distanceM: Int,
)
