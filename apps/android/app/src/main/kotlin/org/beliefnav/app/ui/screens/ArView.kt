package org.beliefnav.app.ui.screens

import android.opengl.GLSurfaceView
import android.view.Surface
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.viewinterop.AndroidView
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import org.beliefnav.ar.ArConfig
import org.beliefnav.ar.ArSession

/** Opens an ARCore session for this screen, or holds the reason it cannot run. */
@Composable
fun rememberArSession(cfg: ArConfig = ArConfig()): Result<ArSession> {
    val context = LocalContext.current
    return remember { runCatching { ArSession(context, cfg) } }
}

/**
 * The camera view of [ar]. The session resumes and pauses with the screen
 * and closes when the view leaves; [onPause] runs before the session pauses
 * (capture mode stops its recording there).
 */
@Composable
fun ArCameraView(
    ar: ArSession,
    modifier: Modifier = Modifier,
    onResumed: () -> Unit = {},
    onPause: () -> Unit = {},
    onProblem: (String) -> Unit = {},
) {
    val context = LocalContext.current
    val resumed by rememberUpdatedState(onResumed)
    val paused by rememberUpdatedState(onPause)
    val problem by rememberUpdatedState(onProblem)
    val view =
        remember {
            GLSurfaceView(context).apply {
                preserveEGLContextOnPause = true
                setEGLContextClientVersion(GLES_VERSION)
                setEGLConfigChooser(8, 8, 8, 8, DEPTH_BITS, 0)
                setRenderer(ar.renderer { display?.rotation ?: Surface.ROTATION_0 })
                renderMode = GLSurfaceView.RENDERMODE_CONTINUOUSLY
                // The phone is held up while the session runs.
                keepScreenOn = true
            }
        }
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    DisposableEffect(lifecycle) {
        // The GL thread stops before the session pauses, so update() never
        // runs on a paused or closed session.
        val observer =
            LifecycleEventObserver { _, event ->
                when (event) {
                    Lifecycle.Event.ON_RESUME -> {
                        runCatching { ar.resume() }
                            .onSuccess {
                                view.onResume()
                                resumed()
                            }.onFailure { problem(it.javaClass.simpleName) }
                    }

                    Lifecycle.Event.ON_PAUSE -> {
                        paused()
                        view.onPause()
                        ar.pause()
                    }

                    else -> {}
                }
            }
        lifecycle.addObserver(observer)
        onDispose {
            lifecycle.removeObserver(observer)
            view.onPause()
            ar.pause()
            ar.close()
        }
    }
    AndroidView({ view }, modifier)
}

private const val GLES_VERSION = 3
private const val DEPTH_BITS = 16
