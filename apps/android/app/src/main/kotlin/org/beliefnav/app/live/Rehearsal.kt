package org.beliefnav.app.live

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import org.beliefnav.contracts.api.LocalizeHypothesis
import org.beliefnav.contracts.api.LocalizeLatency
import org.beliefnav.contracts.api.LocalizeMeta
import org.beliefnav.contracts.api.LocalizeResponse
import org.beliefnav.frames.Se3
import org.beliefnav.frames.Vec3
import org.beliefnav.frames.cvFromGl
import org.beliefnav.frames.rotY
import org.beliefnav.frames.viewHeading
import org.beliefnav.map.BuildingMap
import org.beliefnav.net.LocalizeOutcome

/** The stand-in server of the home rehearsal (Developer only, D-0177). */
@Serializable
data class RehearsalConfig(
    /** Eye height above the walking surface: the map was scanned at chest height. */
    @SerialName("eye_height_m") val eyeHeightM: Double = 1.35,
    /** Server time each answer takes and reports, near the campus p50 (E-09-06). */
    @SerialName("latency_ms") val latencyMs: Long = 150,
    @SerialName("p_correct") val pCorrect: Double = 0.9,
    @SerialName("position_sd_m") val positionSdM: Double = 0.1,
    @SerialName("rotation_sd_rad") val rotationSdRad: Double = 0.02,
    val inliers: Int = 150,
)

/**
 * Answers every query as if the phone stood in the building: the first query
 * fixes where ARCore's world sits in the map, so that the camera is at
 * [startNode] at eye height looking along [headingRad]; every later answer is
 * the ARCore camera pose carried through that alignment, on the floor of its
 * height. Off campus this rehearses guidance, AR and cues on the real phone
 * with only the server simulated. Thread-safe.
 */
class RehearsalServer(
    private val map: BuildingMap,
    private val startNode: String,
    private val headingRad: Double,
    private val cfg: RehearsalConfig = RehearsalConfig(),
    private val sleep: (Long) -> Unit = Thread::sleep,
) {
    @Volatile
    private var mapFromAr: Se3? = null

    fun localize(
        meta: LocalizeMeta,
        @Suppress("UNUSED_PARAMETER") jpeg: ByteArray,
    ): LocalizeOutcome {
        sleep(cfg.latencyMs)
        val camA = Se3.fromRowMajor(meta.arFromCamGl.toDoubleArray())
        val align = synchronized(this) { mapFromAr ?: alignment(camA).also { mapFromAr = it } }
        val camM = align * camA
        val floor = map.floorOfCamera(camM.translation.y)
        val place = map.nearestPlace(camM.translation, floor)?.id ?: startNode
        val pos = cfg.positionSdM * cfg.positionSdM
        val rot = cfg.rotationSdRad * cfg.rotationSdRad
        val cov = DoubleArray(COV_SIZE)
        for (i in 0 until DOF) cov[i * (DOF + 1)] = if (i < DOF / 2) pos else rot
        val h =
            LocalizeHypothesis(
                cvFromGl(camM).toRowMajor().toList(),
                cov.toList(),
                floor,
                place,
                cfg.inliers,
                INLIER_RATIO,
                RETRIEVAL_SIM,
                0.0,
                REPROJ_PX,
                cfg.pCorrect,
            )
        val ms = cfg.latencyMs.toDouble()
        return LocalizeOutcome.Answer(
            LocalizeResponse(meta.requestId, meta.mapVersion, LocalizeLatency(0.0, 0.0, 0.0, ms), listOf(h)),
            rttMs = ms,
        )
    }

    /** T_{M<-A} that puts [camA] at the start node, at eye height, looking along the start heading. */
    private fun alignment(camA: Se3): Se3 {
        val node = map.nodes.getValue(startNode)
        val eye = Vec3(node.xyz[0], map.floorY.getValue(node.floor) + cfg.eyeHeightM, node.xyz[2])
        val r = rotY(headingRad - viewHeading(camA.rotation))
        return Se3(r, eye - r * camA.translation)
    }

    private companion object {
        const val DOF = 6
        const val COV_SIZE = DOF * DOF
        const val INLIER_RATIO = 0.5
        const val RETRIEVAL_SIM = 0.8
        const val REPROJ_PX = 1.0
    }
}
