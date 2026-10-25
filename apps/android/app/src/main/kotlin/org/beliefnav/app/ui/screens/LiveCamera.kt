package org.beliefnav.app.ui.screens

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.layout.layout
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.core.content.ContextCompat
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import org.beliefnav.app.R
import org.beliefnav.app.guidance.ArColors
import org.beliefnav.app.live.LiveGuide
import org.beliefnav.app.ui.theme.LocalDimens
import org.beliefnav.app.ui.theme.Spacing
import org.beliefnav.app.ui.theme.Tokens
import org.beliefnav.ar.ArSession
import org.beliefnav.ar.ScreenLabel

/**
 * The camera under live guidance (UX.md 5.4): asks for the camera, opens the
 * ARCore session, and once it runs hands it to [attach], which starts the
 * live guide; leaving the screen gives the guide to [detach].
 */
@Composable
fun LiveCamera(
    lowVision: Boolean,
    attach: (ArSession) -> LiveGuide?,
    detach: (LiveGuide) -> Unit,
) {
    val context = LocalContext.current
    var granted by remember { mutableStateOf(hasCamera(context)) }
    val ask = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted = it }
    Box(Modifier.fillMaxSize()) {
        if (!granted) {
            Notice(Modifier.align(Alignment.Center)) {
                Text(stringResource(R.string.diag_camera_needed))
                Button({ ask.launch(Manifest.permission.CAMERA) }, Modifier.heightIn(min = LocalDimens.current.touchTarget)) {
                    Text(stringResource(R.string.diag_allow_camera))
                }
            }
            return@Box
        }
        val opened = rememberArSession()
        val ar = opened.getOrNull()
        if (ar == null) {
            val why =
                opened
                    .exceptionOrNull()
                    ?.javaClass
                    ?.simpleName
                    .orEmpty()
            Notice(Modifier.align(Alignment.Center)) { Text(stringResource(R.string.diag_ar_unavailable, why)) }
            return@Box
        }
        var resumed by remember { mutableStateOf(false) }
        var problem by remember { mutableStateOf<String?>(null) }
        ArCameraView(ar, Modifier.fillMaxSize(), onResumed = { resumed = true }, onProblem = { problem = it })
        val label by ar.label.collectAsStateWithLifecycle()
        label?.let { DistanceLabel(it, lowVision) }
        if (resumed) {
            val guide = remember(ar) { attach(ar) }
            DisposableEffect(guide) { onDispose { guide?.let(detach) } }
            if (guide == null) Notice(Modifier.align(Alignment.Center)) { Text(stringResource(R.string.guidance_no_key)) }
        }
        problem?.let { Notice(Modifier.align(Alignment.Center)) { Text(it, color = MaterialTheme.colorScheme.error) } }
    }
}

/**
 * The turn's distance as billboard text with a dark rounded backing (UX.md 7),
 * where the renderer projected the label this frame. TalkBack reads the
 * instruction in the sheet instead.
 */
@Composable
private fun DistanceLabel(
    label: ScreenLabel,
    lowVision: Boolean,
) {
    BoxWithConstraints(Modifier.fillMaxSize()) {
        val x = maxWidth * label.x
        val y = maxHeight * label.y
        Surface(
            Modifier
                .offset(x, y)
                // Centred on the projected point.
                .layout { m, c ->
                    val p = m.measure(c)
                    layout(p.width, p.height) { p.place(-p.width / 2, -p.height / 2) }
                }.clearAndSetSemantics {},
            shape = MaterialTheme.shapes.medium,
            color = Tokens.Brand.ink.copy(alpha = LABEL_ALPHA),
        ) {
            Text(
                stringResource(R.string.ar_distance, label.distanceM),
                Modifier.padding(horizontal = Spacing.m, vertical = Spacing.xs),
                color = if (lowVision) Tokens.HighContrast.primary else Color.White,
                style = if (lowVision) MaterialTheme.typography.headlineMedium else MaterialTheme.typography.titleLarge,
            )
        }
    }
}

/** The AR route colours (UX.md 7): teal with a white edge, or yellow with a black edge at low vision. */
fun arColors(lowVision: Boolean): ArColors =
    if (lowVision) {
        ArColors(Tokens.HighContrast.primary.toArgb(), Color.Black.toArgb(), Tokens.HighContrast.primary.toArgb())
    } else {
        ArColors(
            Tokens.Brand.tealLight
                .copy(alpha = RIBBON_ALPHA)
                .toArgb(),
            Color.White.toArgb(),
            Color.White.toArgb(),
        )
    }

@Composable
private fun Notice(
    modifier: Modifier,
    content: @Composable () -> Unit,
) {
    Surface(
        modifier.padding(Spacing.l),
        shape = MaterialTheme.shapes.medium,
        color = MaterialTheme.colorScheme.surface.copy(alpha = NOTICE_ALPHA),
        contentColor = MaterialTheme.colorScheme.onSurface,
    ) {
        Column(Modifier.padding(Spacing.m)) { content() }
    }
}

private fun hasCamera(context: Context) =
    ContextCompat.checkSelfPermission(context, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED

private const val NOTICE_ALPHA = 0.85f
private const val LABEL_ALPHA = 0.75f
private const val RIBBON_ALPHA = 0.85f
