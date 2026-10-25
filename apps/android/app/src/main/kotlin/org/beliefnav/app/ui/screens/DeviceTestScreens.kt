package org.beliefnav.app.ui.screens

import android.content.Context
import android.os.Build
import android.view.Choreographer
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.beliefnav.app.R
import org.beliefnav.app.ui.theme.LocalDimens
import org.beliefnav.app.ui.theme.Spacing
import org.beliefnav.ar.ArSession
import org.beliefnav.ar.DeviceInfo
import org.beliefnav.ar.MainThreadFrames
import org.beliefnav.ar.OcrAttempt
import org.beliefnav.ar.OcrTest
import org.beliefnav.ar.OcrTestConfig
import org.beliefnav.ar.SoakConfig
import org.beliefnav.ar.SoakTest
import org.beliefnav.ar.T1Report
import org.beliefnav.ar.T3Report
import org.beliefnav.ar.TextReader
import java.io.File
import java.time.Instant
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter

/** Test T3 (docs/17 6): read a door plate at set distances through both image paths. */
@Composable
fun OcrTestScreen(onBack: () -> Unit) {
    ScreenScaffold(stringResource(R.string.title_t3), onBack) { padding ->
        Box(Modifier.fillMaxSize().padding(padding)) { WithAr { ar -> OcrPanel(ar) } }
    }
}

/** Test T1 (docs/17 6), with the T10 memory and jank measures: a long guidance-like load. */
@Composable
fun SoakTestScreen(onBack: () -> Unit) {
    ScreenScaffold(stringResource(R.string.title_t1), onBack) { padding ->
        Box(Modifier.fillMaxSize().padding(padding)) { WithAr { ar -> SoakPanel(ar) } }
    }
}

/** Opens the AR session and its camera view, then shows [content] over it once resumed. */
@Composable
internal fun WithAr(content: @Composable (ArSession) -> Unit) {
    val opened = rememberArSession()
    val ar = opened.getOrNull()
    if (ar == null) {
        Text(
            stringResource(
                R.string.diag_ar_unavailable,
                opened
                    .exceptionOrNull()
                    ?.javaClass
                    ?.simpleName
                    .orEmpty(),
            ),
            Modifier.padding(Spacing.l),
        )
        return
    }
    var resumed by remember { mutableStateOf(false) }
    var problem by remember { mutableStateOf<String?>(null) }
    Box(Modifier.fillMaxSize()) {
        ArCameraView(ar, Modifier.fillMaxSize(), onResumed = { resumed = true }, onProblem = { problem = it })
        if (resumed) content(ar)
        problem?.let { Text(it, Modifier.align(Alignment.Center), color = MaterialTheme.colorScheme.error) }
    }
}

@Composable
private fun OcrPanel(ar: ArSession) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val reader = remember { TextReader() }
    val attempts = remember { mutableStateListOf<OcrAttempt>() }
    val cfg = remember { OcrTestConfig() }
    val test =
        remember {
            OcrTest(cfg, ar.cfg.capture, ar.frameWorker, reader, ar::imageRotationDeg) { a -> scope.launch { attempts.add(a) } }
        }
    DisposableEffect(Unit) {
        ar.startTest(test)
        onDispose {
            test.close()
            reader.close()
        }
    }
    var target by remember { mutableStateOf("") }
    var distance by remember { mutableStateOf(DISTANCES.first()) }
    var saved by remember { mutableStateOf<String?>(null) }
    val hud by ar.hud.collectAsStateWithLifecycle()
    val panel = MaterialTheme.colorScheme.surface.copy(alpha = PANEL_ALPHA)
    val target48 = Modifier.heightIn(min = LocalDimens.current.touchTarget)
    Column(Modifier.fillMaxSize().padding(Spacing.m), verticalArrangement = Arrangement.SpaceBetween) {
        Surface(color = panel, contentColor = MaterialTheme.colorScheme.onSurface, shape = MaterialTheme.shapes.medium) {
            Column(Modifier.padding(Spacing.m), verticalArrangement = Arrangement.spacedBy(Spacing.xs)) {
                Text(hud.test ?: "", style = MaterialTheme.typography.titleMedium)
                for (c in T3Report.cells(attempts.toList())) {
                    Text(stringResource(R.string.t3_cell, c.distanceM, c.path, c.reads, c.attempts, c.msP50))
                }
                attempts.lastOrNull()?.let { Text(stringResource(R.string.t3_last, it.text)) }
            }
        }
        Surface(color = panel, contentColor = MaterialTheme.colorScheme.onSurface, shape = MaterialTheme.shapes.medium) {
            Column(Modifier.padding(Spacing.m), verticalArrangement = Arrangement.spacedBy(Spacing.s)) {
                OutlinedTextField(target, { target = it }, Modifier.fillMaxWidth(), label = { Text(stringResource(R.string.t3_target)) })
                FlowRow(horizontalArrangement = Arrangement.spacedBy(Spacing.s)) {
                    for (d in DISTANCES) {
                        FilterChip(
                            distance == d,
                            { distance = d },
                            { Text(stringResource(R.string.t3_distance, d)) },
                            target48,
                        )
                    }
                }
                Button({ test.measure(distance, target) }, target48.fillMaxWidth(), enabled = target.isNotBlank()) {
                    Text(stringResource(R.string.t3_read))
                }
                OutlinedButton(
                    {
                        val list = attempts.toList()
                        scope.launch {
                            saved =
                                withContext(Dispatchers.IO) {
                                    val cells = T3Report.cells(list)
                                    val report =
                                        T3Report(
                                            createdUtc = Instant.now().toString(),
                                            device = DeviceInfo.of(context),
                                            target = target,
                                            cells = cells,
                                            reachM = T3Report.reach(cells, cfg.minReadRate),
                                            attempts = list,
                                            config = cfg,
                                            captureConfig = ar.cfg.capture,
                                        )
                                    writeReport(context, "t3", report.toJson())
                                }
                        }
                    },
                    target48.fillMaxWidth(),
                    enabled = attempts.isNotEmpty(),
                ) { Text(stringResource(R.string.t3_save)) }
                saved?.let { Text(stringResource(R.string.diag_saved, it)) }
            }
        }
    }
}

@Composable
private fun SoakPanel(ar: ArSession) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val reader = remember { TextReader() }
    var soak by remember { mutableStateOf<SoakTest?>(null) }
    var report by remember { mutableStateOf<T1Report?>(null) }
    var saved by remember { mutableStateOf<String?>(null) }
    var minutes by remember { mutableStateOf(SOAK_MINUTES.last()) }
    val jank = remember { JankMonitor() }
    DisposableEffect(Unit) {
        onDispose {
            soak?.stop()
            jank.stop()
            reader.close()
        }
    }
    val hud by ar.hud.collectAsStateWithLifecycle()
    val panel = MaterialTheme.colorScheme.surface.copy(alpha = PANEL_ALPHA)
    val target48 = Modifier.heightIn(min = LocalDimens.current.touchTarget)
    Column(Modifier.fillMaxSize().padding(Spacing.m), verticalArrangement = Arrangement.SpaceBetween) {
        Surface(color = panel, contentColor = MaterialTheme.colorScheme.onSurface, shape = MaterialTheme.shapes.medium) {
            Column(Modifier.padding(Spacing.m), verticalArrangement = Arrangement.spacedBy(Spacing.xs)) {
                Text(hud.test ?: stringResource(R.string.t1_idle), style = MaterialTheme.typography.titleMedium)
                Text(stringResource(R.string.diag_rate_simple, hud.fps))
                report?.let { r ->
                    Text(stringResource(R.string.t1_result_fps, r.fpsMedian, r.fpsWorstWindow))
                    Text(stringResource(R.string.t1_result_heat, r.maxThermalStatus, r.longestLossS))
                    Text(stringResource(R.string.t1_result_battery, r.batteryUsedPct, r.maxPssMb))
                    r.mainThread?.let { Text(stringResource(R.string.t1_result_jank, it.jankShare * PERCENT)) }
                    Text(stringResource(R.string.t1_result_pass, r.pass.toString()))
                }
                saved?.let { Text(stringResource(R.string.diag_saved, it)) }
            }
        }
        Surface(color = panel, contentColor = MaterialTheme.colorScheme.onSurface, shape = MaterialTheme.shapes.medium) {
            Column(Modifier.padding(Spacing.m), verticalArrangement = Arrangement.spacedBy(Spacing.s)) {
                Text(stringResource(R.string.t1_unplug))
                FlowRow(horizontalArrangement = Arrangement.spacedBy(Spacing.s)) {
                    for (m in SOAK_MINUTES) {
                        FilterChip(
                            minutes == m,
                            { minutes = m },
                            { Text(stringResource(R.string.t1_minutes, m)) },
                            target48,
                        )
                    }
                }
                val running = soak != null && report == null
                Button(
                    {
                        report = null
                        saved = null
                        jank.start()
                        soak =
                            ar.startSoak(SoakConfig(durationS = minutes * SECONDS_PER_MINUTE), reader, { Instant.now().toString() }) { r ->
                                val full = r.withMainThread(jank.stop())
                                val path = writeReport(context, "t1", full.toJson())
                                scope.launch {
                                    report = full
                                    saved = path
                                }
                            }
                    },
                    target48.fillMaxWidth(),
                    enabled = !running,
                ) { Text(stringResource(R.string.t1_start)) }
                OutlinedButton({ soak?.stop() }, target48.fillMaxWidth(), enabled = running) { Text(stringResource(R.string.t1_stop)) }
            }
        }
    }
    LaunchedEffect(report) { if (report != null) soak = null }
}

/**
 * Main-thread frames for test T10: a frame callback on every vsync. The
 * display switches between refresh rates (60 and 120 Hz on the A56), so a
 * frame counts as janky when its interval exceeds twice the median interval
 * of the run, not twice a nominal refresh period.
 */
private class JankMonitor : Choreographer.FrameCallback {
    private val intervals = ArrayList<Long>()
    private var last = 0L
    private var running = false

    fun start() {
        intervals.clear()
        last = 0L
        running = true
        Choreographer.getInstance().postFrameCallback(this)
    }

    override fun doFrame(frameTimeNanos: Long) {
        if (!running) return
        if (last != 0L) intervals.add(frameTimeNanos - last)
        last = frameTimeNanos
        Choreographer.getInstance().postFrameCallback(this)
    }

    fun stop(): MainThreadFrames {
        running = false
        if (intervals.isEmpty()) return MainThreadFrames(0, 0, 0.0)
        val median = intervals.sorted()[intervals.size / 2]
        val janky = intervals.count { it > JANK_FACTOR * median }
        return MainThreadFrames(intervals.size, janky, janky.toDouble() / intervals.size)
    }

    private companion object {
        const val JANK_FACTOR = 2
    }
}

/** Writes a report under the app's external files (no images, no personal data); returns the path. */
internal fun writeReport(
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

private val DISTANCES = listOf(0.5, 1.0, 2.0, 3.0, 4.0)
private val SOAK_MINUTES = listOf(5, 30)
private const val SECONDS_PER_MINUTE = 60.0
private const val PANEL_ALPHA = 0.85f
private const val PERCENT = 100.0
private const val REPORT_DIR = "reports"
private const val STAMP = "yyyyMMdd-HHmmss"
