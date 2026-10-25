package org.beliefnav.app.ui.screens

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.net.wifi.WifiManager
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.core.content.ContextCompat
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.beliefnav.app.R
import org.beliefnav.app.ui.theme.LocalDimens
import org.beliefnav.app.ui.theme.Spacing
import org.beliefnav.ar.ArConfig
import org.beliefnav.ar.ArSession
import org.beliefnav.capture.CaptureRecorder
import org.beliefnav.capture.CaptureSettings
import org.beliefnav.capture.SessionPlan
import org.beliefnav.contracts.api.QuestionTemplate
import org.beliefnav.contracts.capture.AnnotationKind
import org.beliefnav.contracts.capture.CapturePath
import org.beliefnav.contracts.capture.CaptureSummary
import org.beliefnav.contracts.capture.SessionKind
import org.beliefnav.contracts.map.PublicPlace
import org.beliefnav.routing.PlaceSearch
import java.io.File
import java.util.Locale

/**
 * Capture mode (UX.md 5.8, docs/08 2 and 3): set up, record a mapping
 * session, read its summary. Verification frames name places of the map
 * installed on the phone, found with [searchPlaces] (D-0202).
 */
@Composable
fun CaptureScreen(
    searchPlaces: (String) -> List<PlaceSearch.Hit> = { emptyList() },
    onBack: () -> Unit,
) {
    val context = LocalContext.current
    val appVersion =
        remember {
            context.packageManager
                .getPackageInfo(context.packageName, 0)
                .versionName
                .orEmpty()
        }
    var plan by remember { mutableStateOf<Pair<SessionPlan, CaptureSettings>?>(null) }
    var summary by remember { mutableStateOf<Pair<CaptureSummary, String>?>(null) }
    ScreenScaffold(stringResource(R.string.title_capture), onBack) { padding ->
        Box(Modifier.fillMaxSize().padding(padding)) {
            val done = summary
            val p = plan
            when {
                done != null -> SummaryPanel(done.first, done.second, onBack)
                p != null -> RecordingPanel(p.first, p.second, searchPlaces) { s, dir -> summary = s to dir }
                else -> SetupPanel(appVersion) { sp, settings -> plan = sp to settings }
            }
        }
    }
}

private fun granted(
    context: Context,
    permission: String,
) = ContextCompat.checkSelfPermission(context, permission) == PackageManager.PERMISSION_GRANTED

@Composable
private fun SetupPanel(
    appVersion: String,
    onStart: (SessionPlan, CaptureSettings) -> Unit,
) {
    val context = LocalContext.current
    var camera by remember { mutableStateOf(granted(context, Manifest.permission.CAMERA)) }
    var location by remember { mutableStateOf(granted(context, Manifest.permission.ACCESS_FINE_LOCATION)) }
    val ask =
        rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) {
            camera = granted(context, Manifest.permission.CAMERA)
            location = granted(context, Manifest.permission.ACCESS_FINE_LOCATION)
        }
    var building by remember { mutableStateOf(DEFAULT_BUILDING) }
    var kind by remember { mutableStateOf(SessionKind.MAPPING) }
    var floor by remember { mutableIntStateOf(DEFAULT_FLOOR) }
    var path by remember { mutableStateOf(CapturePath.JPEG) }
    var depth by remember { mutableStateOf(true) }
    var operator by remember { mutableStateOf("") }
    val throttled = remember { context.getSystemService(WifiManager::class.java)?.isScanThrottleEnabled ?: true }
    val target = Modifier.heightIn(min = LocalDimens.current.touchTarget)
    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(Spacing.l),
        verticalArrangement = Arrangement.spacedBy(Spacing.m),
    ) {
        OutlinedTextField(
            building,
            { building = it.trim() },
            Modifier.fillMaxWidth(),
            label = { Text(stringResource(R.string.cap_building)) },
        )
        Text(stringResource(R.string.cap_kind), style = MaterialTheme.typography.titleSmall)
        FlowRow(horizontalArrangement = Arrangement.spacedBy(Spacing.s)) {
            for (k in SessionKind.entries) {
                FilterChip(kind == k, { kind = k }, { Text(kindText(k)) }, target)
            }
        }
        Text(stringResource(R.string.cap_start_floor), style = MaterialTheme.typography.titleSmall)
        FloorStepper(floor) { floor = it }
        Text(stringResource(R.string.cap_path), style = MaterialTheme.typography.titleSmall)
        Row(horizontalArrangement = Arrangement.spacedBy(Spacing.s)) {
            FilterChip(path == CapturePath.JPEG, { path = CapturePath.JPEG }, { Text(stringResource(R.string.cap_path_jpeg)) }, target)
            FilterChip(
                path == CapturePath.RECORDING,
                { path = CapturePath.RECORDING },
                { Text(stringResource(R.string.cap_path_recording)) },
                target,
            )
        }
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Text(stringResource(R.string.cap_depth), Modifier.weight(1f))
            Switch(depth, { depth = it })
        }
        OutlinedTextField(operator, {
            operator = it.take(OPERATOR_CHARS)
        }, Modifier.fillMaxWidth(), label = { Text(stringResource(R.string.cap_operator)) })
        if (throttled) Text(stringResource(R.string.cap_throttled), color = MaterialTheme.colorScheme.error)
        if (!location) Text(stringResource(R.string.cap_no_location), color = MaterialTheme.colorScheme.error)
        if (!camera || !location) {
            OutlinedButton(
                {
                    ask.launch(
                        arrayOf(
                            Manifest.permission.CAMERA,
                            Manifest.permission.ACCESS_FINE_LOCATION,
                            Manifest.permission.ACCESS_COARSE_LOCATION,
                        ),
                    )
                },
                target.fillMaxWidth(),
            ) { Text(stringResource(R.string.cap_allow)) }
        }
        Button(
            {
                onStart(
                    SessionPlan(kind, building, floor, operator.ifBlank { null }, appVersion),
                    CaptureSettings(path = path, depth = depth),
                )
            },
            target.fillMaxWidth(),
            enabled = camera && building.isNotBlank(),
        ) { Text(stringResource(R.string.cap_start)) }
    }
}

@Composable
private fun kindText(k: SessionKind): String =
    stringResource(
        when (k) {
            SessionKind.MAPPING -> R.string.cap_kind_mapping
            SessionKind.HELD_OUT -> R.string.cap_kind_held_out
            SessionKind.STAIR_BRIDGE -> R.string.cap_kind_stairs
            SessionKind.LIFT_LOBBY -> R.string.cap_kind_lift
            SessionKind.TEST -> R.string.cap_kind_test
        },
    )

@Composable
private fun FloorStepper(
    floor: Int,
    onChange: (Int) -> Unit,
) {
    val target = Modifier.heightIn(min = LocalDimens.current.touchTarget)
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(Spacing.s)) {
        OutlinedButton({ onChange(floor - 1) }, target) { Text(stringResource(R.string.cap_floor_down)) }
        Text(stringResource(R.string.cap_floor, floor), style = MaterialTheme.typography.titleMedium)
        OutlinedButton({ onChange(floor + 1) }, target) { Text(stringResource(R.string.cap_floor_up)) }
    }
}

@Composable
private fun RecordingPanel(
    plan: SessionPlan,
    settings: CaptureSettings,
    searchPlaces: (String) -> List<PlaceSearch.Hit>,
    onDone: (CaptureSummary, String) -> Unit,
) {
    val context = LocalContext.current
    val opened = rememberArSession(ArConfig(depth = settings.depth))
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
    var recorder by remember { mutableStateOf<CaptureRecorder?>(null) }
    var resumed by remember { mutableStateOf(false) }
    var stopping by remember { mutableStateOf(false) }
    var problem by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()
    val root = remember { File(context.getExternalFilesDir(null), SESSIONS_DIR) }

    fun finish() {
        val r = recorder ?: return
        if (stopping) return
        stopping = true
        scope.launch {
            val s = withContext(Dispatchers.IO) { r.stop() }
            onDone(s, r.writer.dir.absolutePath)
        }
    }
    LaunchedEffect(resumed) {
        if (resumed && recorder == null) {
            recorder =
                runCatching { CaptureRecorder(context, ar, settings, plan, root).also { it.start() } }
                    .onFailure { problem = it.javaClass.simpleName + ": " + it.message.orEmpty() }
                    .getOrNull()
        }
    }
    BackHandler { finish() }
    Box(Modifier.fillMaxSize()) {
        ArCameraView(
            ar,
            Modifier.fillMaxSize(),
            onResumed = { resumed = true },
            // Leaving the app ends the session: ARCore stops when it pauses.
            onPause = {
                recorder?.takeIf { !stopping }?.let {
                    stopping = true
                    onDone(it.stop(), it.writer.dir.absolutePath)
                }
            },
            onProblem = { problem = it },
        )
        recorder?.let { r -> RecordingControls(r, ar, stopping, problem, searchPlaces) { finish() } }
            ?: Text(problem ?: stringResource(R.string.cap_starting), Modifier.align(Alignment.Center).padding(Spacing.l))
    }
}

@Composable
private fun RecordingControls(
    r: CaptureRecorder,
    ar: ArSession,
    stopping: Boolean,
    problem: String?,
    searchPlaces: (String) -> List<PlaceSearch.Hit>,
    onStop: () -> Unit,
) {
    val status by r.status.collectAsStateWithLifecycle()
    val hud by ar.hud.collectAsStateWithLifecycle()
    var floor by remember { mutableIntStateOf(status.floor) }
    var poi by remember { mutableStateOf(false) }
    var verify by remember { mutableStateOf(false) }
    val panel = MaterialTheme.colorScheme.surface.copy(alpha = PANEL_ALPHA)
    val target = Modifier.heightIn(min = LocalDimens.current.touchTarget)
    Column(Modifier.fillMaxSize().padding(Spacing.m), verticalArrangement = Arrangement.SpaceBetween) {
        Surface(color = panel, contentColor = MaterialTheme.colorScheme.onSurface, shape = MaterialTheme.shapes.medium) {
            Column(Modifier.padding(Spacing.m), verticalArrangement = Arrangement.spacedBy(Spacing.xs)) {
                Text(
                    if (status.waiting) {
                        stringResource(R.string.cap_waiting)
                    } else {
                        stringResource(R.string.cap_status_time, minutes(status.elapsedS), status.floor)
                    },
                    style = MaterialTheme.typography.titleMedium,
                )
                Text(stringResource(R.string.cap_status_counts, status.frames, status.images, status.wifiScans))
                Text(
                    if (hud.tracking ==
                        TRACKING
                    ) {
                        stringResource(R.string.diag_tracking)
                    } else {
                        stringResource(R.string.diag_not_tracking, hud.tracking, hud.failure.orEmpty())
                    },
                )
                if (r.wifiThrottled) Text(stringResource(R.string.cap_throttled_short), color = MaterialTheme.colorScheme.error)
                problem?.let { Text(it, color = MaterialTheme.colorScheme.error) }
            }
        }
        Surface(color = panel, contentColor = MaterialTheme.colorScheme.onSurface, shape = MaterialTheme.shapes.medium) {
            if (verify) {
                VerifyPanel(r, searchPlaces) { verify = false }
                return@Surface
            }
            Column(Modifier.padding(Spacing.m), verticalArrangement = Arrangement.spacedBy(Spacing.s)) {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(Spacing.s)) {
                    FloorStepper(floor) { floor = it }
                    Button({ r.annotate(AnnotationKind.FLOOR, floor = floor) }, target) { Text(stringResource(R.string.cap_set_floor)) }
                }
                FlowRow(horizontalArrangement = Arrangement.spacedBy(Spacing.s), verticalArrangement = Arrangement.spacedBy(Spacing.s)) {
                    OutlinedButton({ r.annotate(AnnotationKind.LIFT_DOOR) }, target) { Text(stringResource(R.string.cap_lift_door)) }
                    OutlinedButton({ r.annotate(AnnotationKind.STAIRS_START) }, target) { Text(stringResource(R.string.cap_stairs_start)) }
                    OutlinedButton({ r.annotate(AnnotationKind.STAIRS_END) }, target) { Text(stringResource(R.string.cap_stairs_end)) }
                    OutlinedButton({ r.annotate(AnnotationKind.ENTRANCE) }, target) { Text(stringResource(R.string.cap_entrance)) }
                    OutlinedButton({ poi = true }, target) { Text(stringResource(R.string.cap_poi)) }
                    OutlinedButton({ verify = true }, target) { Text(stringResource(R.string.cap_verify)) }
                }
                Button(onStop, target.fillMaxWidth(), enabled = !stopping) {
                    Text(stringResource(if (stopping) R.string.cap_stopping else R.string.cap_stop))
                }
            }
        }
    }
    if (poi) {
        var note by remember { mutableStateOf("") }
        AlertDialog(
            onDismissRequest = { poi = false },
            confirmButton = {
                TextButton({
                    r.annotate(AnnotationKind.POI, note = note)
                    poi = false
                }) { Text(stringResource(R.string.cap_poi_save)) }
            },
            dismissButton = { TextButton({ poi = false }) { Text(stringResource(R.string.action_close)) } },
            title = { Text(stringResource(R.string.cap_poi)) },
            text = { OutlinedTextField(note, { note = it }, label = { Text(stringResource(R.string.cap_poi_note)) }) },
        )
    }
}

/**
 * Verification frames (D-0202): pick a place of the installed map and a
 * question, point the camera at the place and tap the true answer; each tap
 * keeps that frame with its label.
 */
@Composable
private fun VerifyPanel(
    r: CaptureRecorder,
    searchPlaces: (String) -> List<PlaceSearch.Hit>,
    onClose: () -> Unit,
) {
    var query by remember { mutableStateOf("") }
    var place by remember { mutableStateOf<PublicPlace?>(null) }
    var question by remember { mutableStateOf(QuestionTemplate.OPEN) }
    var yes by remember { mutableIntStateOf(0) }
    var no by remember { mutableIntStateOf(0) }
    val target = Modifier.heightIn(min = LocalDimens.current.touchTarget)
    Column(Modifier.padding(Spacing.m), verticalArrangement = Arrangement.spacedBy(Spacing.s)) {
        Text(stringResource(R.string.cap_verify), style = MaterialTheme.typography.titleMedium)
        val p = place
        if (p == null) {
            OutlinedTextField(query, { query = it }, Modifier.fillMaxWidth(), singleLine = true, label = {
                Text(stringResource(R.string.cap_verify_place))
            })
            val hits = if (query.isBlank()) emptyList() else searchPlaces(query).take(MAX_PLACE_HITS)
            if (query.isNotBlank() && hits.isEmpty()) Text(stringResource(R.string.cap_verify_no_places))
            for (h in hits) {
                TextButton({ place = h.place }, target) { Text(stringResource(R.string.cap_verify_hit, h.place.name, h.place.floor)) }
            }
        } else {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(p.name, Modifier.weight(1f), style = MaterialTheme.typography.titleSmall)
                TextButton({
                    place = null
                    query = ""
                }, target) { Text(stringResource(R.string.cap_verify_change)) }
            }
            FlowRow(horizontalArrangement = Arrangement.spacedBy(Spacing.s)) {
                for (q in QuestionTemplate.entries) {
                    FilterChip(question == q, { question = q }, { Text(stringResource(questionLabel(q))) }, target)
                }
            }
            Text(stringResource(R.string.cap_verify_hint))
            Text(stringResource(R.string.cap_verify_counts, yes, no))
            Row(horizontalArrangement = Arrangement.spacedBy(Spacing.s)) {
                Button({
                    r.annotate(AnnotationKind.VERIFY, note = p.name, place = p.sceneNode, question = question, answer = true)
                    yes++
                }, target.weight(1f)) { Text(stringResource(R.string.action_yes)) }
                OutlinedButton({
                    r.annotate(AnnotationKind.VERIFY, note = p.name, place = p.sceneNode, question = question, answer = false)
                    no++
                }, target.weight(1f)) { Text(stringResource(R.string.action_no)) }
            }
        }
        OutlinedButton(onClose, target.fillMaxWidth()) { Text(stringResource(R.string.cap_verify_done)) }
    }
}

private fun questionLabel(q: QuestionTemplate): Int =
    when (q) {
        QuestionTemplate.OPEN -> R.string.cap_question_open
        QuestionTemplate.PRESENT -> R.string.cap_question_present
        QuestionTemplate.WORKING -> R.string.cap_question_working
        QuestionTemplate.FREE_SEAT -> R.string.cap_question_free_seat
    }

@Composable
private fun SummaryPanel(
    s: CaptureSummary,
    dir: String,
    onBack: () -> Unit,
) {
    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(Spacing.l),
        verticalArrangement = Arrangement.spacedBy(Spacing.s),
    ) {
        val ok = s.monotonic && s.droppedFrames == 0 && s.skippedImages == 0
        Text(stringResource(if (ok) R.string.cap_sum_ok else R.string.cap_sum_check), style = MaterialTheme.typography.headlineSmall)
        Text(stringResource(R.string.cap_sum_time, minutes(s.durationS), s.frames, s.droppedFrames, s.maxGapMs))
        Text(stringResource(R.string.cap_sum_tracking, s.trackingShare * PERCENT, s.trackingLosses, s.longestLossS))
        Text(stringResource(R.string.cap_sum_media, s.images, s.skippedImages, s.depthFrames))
        Text(stringResource(R.string.cap_sum_imu, s.imuRates.accelHz, s.imuRates.gyroHz, s.imuRates.magHz))
        Text(stringResource(R.string.cap_sum_other, s.wifiScans, s.annotations, s.floors.joinToString(", "), s.clockSamples))
        Text(stringResource(R.string.cap_sum_monotonic, stringResource(if (s.monotonic) R.string.cap_yes else R.string.cap_no)))
        Text(stringResource(R.string.cap_sum_size, s.bytes / BYTES_PER_MB))
        Text(stringResource(R.string.diag_saved, dir))
        Button(onBack, Modifier.fillMaxWidth().heightIn(min = LocalDimens.current.touchTarget)) { Text(stringResource(R.string.cap_done)) }
    }
}

private fun minutes(s: Double): String =
    String.format(
        Locale.ROOT,
        "%d:%02d",
        s.toInt() / SECONDS_PER_MINUTE,
        s.toInt() % SECONDS_PER_MINUTE,
    )

private const val DEFAULT_BUILDING = "bmsce_pj"
private const val DEFAULT_FLOOR = 4
private const val OPERATOR_CHARS = 8
private const val SESSIONS_DIR = "sessions"
private const val TRACKING = "TRACKING"
private const val PANEL_ALPHA = 0.85f
private const val PERCENT = 100.0
private const val BYTES_PER_MB = 1L shl 20
private const val SECONDS_PER_MINUTE = 60
private const val MAX_PLACE_HITS = 5
