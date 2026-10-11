package org.beliefnav.ar

import android.opengl.GLES30
import android.opengl.GLSurfaceView
import android.os.SystemClock
import com.google.ar.core.Camera
import com.google.ar.core.CameraIntrinsics
import com.google.ar.core.Frame
import com.google.ar.core.Pose
import com.google.ar.core.Session
import com.google.ar.core.TrackingState
import com.google.ar.core.exceptions.CameraNotAvailableException
import com.google.ar.core.exceptions.SessionPausedException
import org.beliefnav.frames.Quaternion
import org.beliefnav.frames.Se3
import org.beliefnav.frames.Vec3
import org.beliefnav.frames.cameraPositionYaw
import org.beliefnav.frames.rotationFromQuaternion
import org.beliefnav.frames.viewPitch
import javax.microedition.khronos.egl.EGLConfig
import javax.microedition.khronos.opengles.GL10

/**
 * The GL thread of the AR session (docs/06 6): session.update(), the camera
 * background, frame statistics, and a pose display refreshed every
 * [ArConfig.hudPeriodMs]. Heavy work never runs here.
 */
class ArRenderer internal constructor(
    private val session: Session,
    private val cfg: ArConfig,
    private val stats: FrameStats,
    private val ring: FrameRing,
    private val textureSize: Size?,
    private val rotation: () -> Int,
    private val onFrame: (Frame, FrameRecord) -> Unit,
    private val onHud: (HudState) -> Unit,
) : GLSurfaceView.Renderer {
    private val background = CameraBackground()
    private val readback = TextureReadback(cfg.capture.pixelBuffers)

    /** A running device test, stepped once per frame; cleared when it finishes. */
    @Volatile
    var test: FrameTest? = null

    /** Display rotation in degrees, for turning camera images upright. */
    @Volatile
    var displayDeg = 0
        private set
    private var width = 0
    private var height = 0
    private var lastRotation = NO_ROTATION
    private var lastHudNs = 0L

    /** Image and texture intrinsics, read on the first tracked frame (fixed for a camera mode). */
    @Volatile
    var intrinsics: IntrinsicsPair? = null
        private set

    override fun onSurfaceCreated(
        gl: GL10?,
        config: EGLConfig?,
    ) {
        GLES30.glClearColor(0f, 0f, 0f, 1f)
        background.create()
        session.setCameraTextureName(background.textureId)
        textureSize?.let { readback.create(background.textureId, it.width, it.height) }
    }

    override fun onSurfaceChanged(
        gl: GL10?,
        w: Int,
        h: Int,
    ) {
        GLES30.glViewport(0, 0, w, h)
        width = w
        height = h
        lastRotation = NO_ROTATION
    }

    override fun onDrawFrame(gl: GL10?) {
        GLES30.glClear(GLES30.GL_COLOR_BUFFER_BIT or GLES30.GL_DEPTH_BUFFER_BIT)
        val r = rotation()
        if (r != lastRotation) {
            session.setDisplayGeometry(r, width, height)
            lastRotation = r
            displayDeg = r * QUARTER_TURN
        }
        val start = System.nanoTime()
        val frame =
            try {
                session.update()
            } catch (e: CameraNotAvailableException) {
                onHud(HudState.START.copy(error = e.message ?: e.javaClass.simpleName))
                return
            } catch (_: SessionPausedException) {
                return
            }
        val end = System.nanoTime()
        background.draw(frame)
        val camera = frame.camera
        val tracking = camera.trackingState == TrackingState.TRACKING
        if (frame.timestamp != 0L) {
            stats.add(frame.timestamp, end - start, end, SystemClock.elapsedRealtimeNanos(), tracking)
            val pair = IntrinsicsPair(camera.imageIntrinsics.toData(), camera.textureIntrinsics.toData())
            val record =
                FrameRecord(frame.timestamp, camera.pose.toSe3(), tracking, pair.image, pair.texture, camera.trackingFailureReason.name)
            ring.push(record)
            if (tracking && intrinsics == null) intrinsics = pair
            onFrame(frame, record)
            test?.let { t ->
                if (readback.created) t.onFrame(frame, readback, record)
                if (t.done) test = null
            }
        }

        if (end - lastHudNs >= cfg.hudPeriodMs * NS_PER_MS) {
            lastHudNs = end
            onHud(hud(camera, tracking))
        }
    }

    private fun hud(
        camera: Camera,
        tracking: Boolean,
    ): HudState {
        val pose = if (tracking) camera.pose.toSe3() else null
        val py = pose?.let { cameraPositionYaw(it) }
        return HudState(
            tracking = camera.trackingState.name,
            failure = if (tracking) null else camera.trackingFailureReason.name,
            position = py?.position,
            yawDeg = py?.let { Math.toDegrees(it.yaw) },
            pitchDeg = pose?.let { Math.toDegrees(viewPitch(it.rotation)) },
            fps = stats.fpsMedian(),
            frames = stats.frames(),
            test = test?.status,
        )
    }

    private companion object {
        const val NO_ROTATION = -1
        const val QUARTER_TURN = 90
        const val NS_PER_MS = 1_000_000L
    }
}

/** ARCore camera pose as T_{A<-C_gl} (CLAUDE.md rule 1). */
internal fun Pose.toSe3(): Se3 =
    Se3(
        rotationFromQuaternion(Quaternion(qx().toDouble(), qy().toDouble(), qz().toDouble(), qw().toDouble())),
        Vec3(tx().toDouble(), ty().toDouble(), tz().toDouble()),
    )

internal fun CameraIntrinsics.toData(): Intrinsics {
    val f = focalLength
    val c = principalPoint
    val d = imageDimensions
    return Intrinsics(f[0].toDouble(), f[1].toDouble(), c[0].toDouble(), c[1].toDouble(), d[0], d[1])
}
