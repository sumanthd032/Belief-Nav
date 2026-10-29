package org.beliefnav.ar

import android.opengl.GLES30
import android.opengl.GLSurfaceView
import android.opengl.Matrix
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
 * background, the AR route of [scene] (D-0182), frame statistics, and a pose
 * display refreshed every [ArConfig.hudPeriodMs]. Heavy work never runs here.
 */
class ArRenderer internal constructor(
    private val session: Session,
    private val cfg: ArConfig,
    private val stats: FrameStats,
    private val ring: FrameRing,
    private val textureSize: Size?,
    private val rotation: () -> Int,
    private val onFrame: (Frame, FrameRecord) -> Unit,
    /** The route to draw now, or null. */
    private val scene: () -> RouteScene?,
    /** Where the turn label sits on the view this frame, or null when hidden. */
    private val onLabel: (ScreenLabel?) -> Unit,
    private val onHud: (HudState) -> Unit,
) : GLSurfaceView.Renderer {
    private val background = CameraBackground()
    private val readback = TextureReadback(cfg.capture.pixelBuffers)
    private val route = RouteLayer(cfg.route)
    private val view = FloatArray(MAT4)
    private val projection = FloatArray(MAT4)
    private val viewProjection = FloatArray(MAT4)
    private val point = FloatArray(VEC4)
    private val clip = FloatArray(VEC4)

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
        route.create()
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
        drawRoute(camera, tracking)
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

    /** Tracking lost freezes nothing in the map but hides the route, so it never drifts on screen (docs/06 §9). */
    private fun drawRoute(
        camera: Camera,
        tracking: Boolean,
    ) {
        val s = scene()
        if (s == null || !tracking) {
            onLabel(null)
            return
        }
        camera.getViewMatrix(view, 0)
        camera.getProjectionMatrix(projection, 0, cfg.route.nearM.toFloat(), cfg.route.farM.toFloat())
        val pose = camera.pose
        route.draw(s, view, projection, Vec3(pose.tx().toDouble(), pose.ty().toDouble(), pose.tz().toDouble()))
        onLabel(label(s))
    }

    /** The turn label's place on the view, or null when it is behind the camera or has no distance. */
    private fun label(s: RouteScene): ScreenLabel? {
        val t = s.turn ?: return null
        val d = t.distanceM ?: return null
        val p = s.arFromScene.transformPoint(t.labelAt)
        point[0] = p.x.toFloat()
        point[1] = p.y.toFloat()
        point[2] = p.z.toFloat()
        point[3] = 1f
        Matrix.multiplyMM(viewProjection, 0, projection, 0, view, 0)
        Matrix.multiplyMV(clip, 0, viewProjection, 0, point, 0)
        val w = clip[3]
        if (w <= 0f) return null
        return ScreenLabel((clip[0] / w + 1f) / 2f, (1f - clip[1] / w) / 2f, d)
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
        const val MAT4 = 16
        const val VEC4 = 4
    }
}

/** ARCore camera pose as T_{A<-C_gl} (CONTRIBUTING.md rule 1). */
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
