package org.beliefnav.app.ui.screens

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.opengl.GLSurfaceView
import android.os.Build
import android.view.Surface
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.content.ContextCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.beliefnav.app.R
import org.beliefnav.app.ui.theme.LocalDimens
import org.beliefnav.app.ui.theme.Spacing
import org.beliefnav.ar.ArSession
import java.io.File
import java.time.Instant
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter

/**
 * Diagnostics (UX.md 4): the ARCore session with a pose display, and the
 * capability report of docs/10 P0.5 saved as JSON on the phone (S4.5).
 */
@Composable
fun DiagnosticsScreen(onBack: () -> Unit) {
    val context = LocalContext.current
    var granted by remember { mutableStateOf(hasCamera(context)) }
    val ask = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted = it }
    ScreenScaffold(stringResource(R.string.title_diagnostics), onBack) { padding ->
        Box(Modifier.fillMaxSize().padding(padding)) {
            if (granted) {
                ArPanel()
            } else {
                Column(Modifier.padding(Spacing.l), verticalArrangement = Arrangement.spacedBy(Spacing.m)) {
                    Text(stringResource(R.string.diag_camera_needed))
                    Button({ ask.launch(Manifest.permission.CAMERA) }, Modifier.heightIn(min = LocalDimens.current.touchTarget)) {
                        Text(stringResource(R.string.diag_allow_camera))
                    }
                }
            }
        }
    }
}

private fun hasCamera(context: Context) =
    ContextCompat.checkSelfPermission(context, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED

@Composable
private fun ArPanel() {
    val context = LocalContext.current
    val opened = remember { runCatching { ArSession(context) } }
    val ar = opened.getOrNull()
    if (ar == null) {
        val reason =
            opened
                .exceptionOrNull()
                ?.javaClass
                ?.simpleName
                .orEmpty()
        Text(stringResource(R.string.diag_ar_unavailable, reason), Modifier.padding(Spacing.l))
        return
    }
    var problem by remember { mutableStateOf<String?>(null) }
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
                            .onSuccess { view.onResume() }
                            .onFailure { problem = it.javaClass.simpleName }
                    }

                    Lifecycle.Event.ON_PAUSE -> {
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
    val hud by ar.hud.collectAsStateWithLifecycle()
    val scope = rememberCoroutineScope()
    var saved by remember { mutableStateOf<String?>(null) }
    Box(Modifier.fillMaxSize()) {
        AndroidView({ view }, Modifier.fillMaxSize())
        val panel = MaterialTheme.colorScheme.surface.copy(alpha = PANEL_ALPHA)
        Surface(Modifier.align(Alignment.TopStart).padding(Spacing.m), color = panel, shape = MaterialTheme.shapes.medium) {
            Column(Modifier.padding(Spacing.m), verticalArrangement = Arrangement.spacedBy(Spacing.xs)) {
                Text(
                    if (hud.failure == null && hud.tracking == TRACKING) {
                        stringResource(R.string.diag_tracking)
                    } else {
                        stringResource(R.string.diag_not_tracking, hud.tracking, hud.failure.orEmpty())
                    },
                    style = MaterialTheme.typography.titleMedium,
                )
                hud.position?.let { Text(stringResource(R.string.diag_position, it.x, it.y, it.z)) }
                val yaw = hud.yawDeg
                val pitch = hud.pitchDeg
                if (yaw != null && pitch != null) Text(stringResource(R.string.diag_angles, yaw, pitch))
                Text(pluralStringResource(R.plurals.diag_rate, hud.frames, hud.fps, hud.frames))
                ar.selectedMode?.let { Text(stringResource(R.string.diag_mode, it.cpuImage.toString(), it.texture.toString(), it.fpsMax)) }
                Text(pluralStringResource(R.plurals.diag_modes, ar.modes.size, ar.modes.size))
                hud.test?.let { Text(stringResource(R.string.diag_test_running, it)) }
                (problem ?: hud.error)?.let { Text(it, color = MaterialTheme.colorScheme.error) }
            }
        }
        Column(
            Modifier.align(Alignment.BottomCenter).fillMaxWidth().padding(Spacing.l),
            verticalArrangement = Arrangement.spacedBy(Spacing.s),
        ) {
            saved?.let {
                Surface(color = panel, shape = MaterialTheme.shapes.medium) {
                    Text(stringResource(R.string.diag_saved, it), Modifier.padding(Spacing.m))
                }
            }
            val target = Modifier.fillMaxWidth().heightIn(min = LocalDimens.current.touchTarget)
            Button({ scope.launch { saved = withContext(Dispatchers.IO) { saveReport(context, ar) } } }, target) {
                Text(stringResource(R.string.diag_save_report))
            }
            OutlinedButton(
                {
                    ar.startCaptureTest({ Instant.now().toString() }) { report ->
                        val path = write(context, "t2", report.toJson())
                        scope.launch { saved = path }
                    }
                },
                target,
                enabled = hud.test == null,
            ) { Text(stringResource(R.string.diag_run_t2)) }
        }
    }
}

private fun saveReport(
    context: Context,
    ar: ArSession,
): String = write(context, "capability", ar.report(Instant.now().toString()).toJson())

/** Writes a report under the app's external files (no images, no personal data); returns the path. */
private fun write(
    context: Context,
    kind: String,
    json: String,
): String {
    val stamp = DateTimeFormatter.ofPattern(STAMP).withZone(ZoneOffset.UTC).format(Instant.now())
    val dir = File(context.getExternalFilesDir(null), REPORT_DIR).apply { mkdirs() }
    val file = File(dir, "$kind-${Build.MODEL}-$stamp.json")
    file.writeText(json)
    return file.absolutePath
}

private const val TRACKING = "TRACKING"
private const val GLES_VERSION = 3
private const val DEPTH_BITS = 16
private const val PANEL_ALPHA = 0.85f
private const val REPORT_DIR = "reports"
private const val STAMP = "yyyyMMdd-HHmmss"
