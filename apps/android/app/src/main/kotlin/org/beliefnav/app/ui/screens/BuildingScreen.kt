package org.beliefnav.app.ui.screens

import android.Manifest
import android.content.pm.PackageManager
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.ListItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.launch
import org.beliefnav.app.R
import org.beliefnav.app.UiConfig
import org.beliefnav.app.live.SavedBuilding
import org.beliefnav.app.live.parseLocationCode
import org.beliefnav.app.ui.CodeLoad
import org.beliefnav.app.ui.theme.LocalDimens
import org.beliefnav.app.ui.theme.Spacing
import org.beliefnav.ar.ArSession
import org.beliefnav.ar.CodeScanner
import org.beliefnav.ar.QueryCapture
import org.beliefnav.ar.scaleFactor
import org.beliefnav.ar.toNv21
import java.util.concurrent.atomic.AtomicBoolean

/**
 * Choose a building (PRODUCT.md §9, D-0185): scan the QR code at the entrance
 * or type the building's code, and its map downloads and is checked; saved
 * buildings switch offline. [initialCode] comes from a poster link and loads
 * at once. Without [onBack] this is the first screen of the app.
 */
@Composable
fun BuildingScreen(
    buildings: List<SavedBuilding>,
    current: SavedBuilding?,
    initialCode: String?,
    cfg: UiConfig,
    load: suspend (String) -> CodeLoad,
    onSelect: (String) -> Unit,
    onDemo: () -> Unit,
    onDone: () -> Unit,
    onBack: (() -> Unit)?,
) {
    var code by rememberSaveable { mutableStateOf(initialCode.orEmpty()) }
    var busy by remember { mutableStateOf(false) }
    var result by remember { mutableStateOf<CodeLoad?>(null) }
    var scanning by rememberSaveable { mutableStateOf(false) }
    val scope = rememberCoroutineScope()

    fun submit(text: String) {
        if (busy) return
        busy = true
        result = null
        scope.launch {
            val r = load(text)
            busy = false
            result = r
            if (r is CodeLoad.Loaded) onDone()
        }
    }
    LaunchedEffect(initialCode) { initialCode?.let { submit(it) } }

    val form: @Composable (Modifier) -> Unit = { padding ->
        Column(
            Modifier
                .fillMaxSize()
                .then(padding)
                .verticalScroll(rememberScrollState())
                .padding(Spacing.l),
            verticalArrangement = Arrangement.spacedBy(Spacing.m),
        ) {
            Text(stringResource(R.string.building_intro), style = MaterialTheme.typography.titleMedium)
            val target = Modifier.fillMaxWidth().heightIn(min = maxOf(LocalDimens.current.touchTarget, BIG_BUTTON))
            val shape = MaterialTheme.shapes.medium
            Button({ scanning = true }, target, enabled = !busy, shape = shape) {
                Text(stringResource(R.string.action_scan_code), style = MaterialTheme.typography.titleMedium)
            }
            OutlinedTextField(
                value = code,
                onValueChange = { code = it },
                modifier = Modifier.fillMaxWidth(),
                shape = shape,
                label = { Text(stringResource(R.string.building_code_label)) },
                singleLine = true,
                keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Characters, imeAction = ImeAction.Go),
                keyboardActions = KeyboardActions(onGo = { submit(code) }),
            )
            OutlinedButton({ submit(code) }, target, enabled = !busy && code.isNotBlank(), shape = shape) {
                Text(stringResource(R.string.action_load_building))
            }
            if (busy) {
                Text(stringResource(R.string.building_loading))
                LinearProgressIndicator(Modifier.fillMaxWidth())
            }
            result?.let { r -> message(r)?.let { Text(it, color = MaterialTheme.colorScheme.error) } }
            if (buildings.isNotEmpty()) {
                Text(
                    stringResource(R.string.building_saved),
                    style = MaterialTheme.typography.titleLarge,
                    modifier = Modifier.semantics { heading() },
                )
                for (b in buildings) {
                    val isCurrent = b.buildingId == current?.buildingId
                    GlassCard(
                        Modifier.fillMaxWidth().heightIn(min = LocalDimens.current.touchTarget),
                        tint = if (isCurrent) MaterialTheme.colorScheme.primary else null,
                        onClick = {
                            onSelect(b.buildingId)
                            onDone()
                        },
                    ) {
                        Row(
                            Modifier.padding(Spacing.l),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(Spacing.m),
                        ) {
                            IconTile(
                                R.drawable.ic_pin,
                                MaterialTheme.colorScheme.primaryContainer,
                                MaterialTheme.colorScheme.onPrimaryContainer,
                                size = 40.dp,
                                iconSize = 20.dp,
                            )
                            Column(Modifier.weight(1f)) {
                                Text(b.name, style = MaterialTheme.typography.titleMedium)
                                if (isCurrent) {
                                    Text(
                                        stringResource(R.string.building_current),
                                        style = MaterialTheme.typography.bodySmall,
                                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                                    )
                                }
                            }
                        }
                    }
                }
            }
            if (onBack == null) TextButton(onDemo, target) { Text(stringResource(R.string.action_demo_building)) }
        }
    }
    val body: @Composable (Modifier) -> Unit = { padding ->
        if (scanning) {
            QrScanner(cfg, padding) { scanned ->
                scanning = false
                code = scanned
                submit(scanned)
            }
        } else {
            form(padding)
        }
    }
    if (onBack != null) {
        ScreenScaffold(stringResource(R.string.title_building), onBack) { padding -> body(Modifier.padding(padding)) }
    } else {
        Box(
            Modifier
                .fillMaxSize()
                .background(MaterialTheme.colorScheme.surface)
                .brandGlow(isMidnight()),
        ) {
            Column(Modifier.windowInsetsPadding(WindowInsets.safeDrawing)) {
                Row(Modifier.padding(start = Spacing.l, top = Spacing.l), verticalAlignment = Alignment.CenterVertically) {
                    BrandMark()
                }
                Text(
                    stringResource(R.string.title_building),
                    style = MaterialTheme.typography.headlineMedium,
                    modifier = Modifier.padding(Spacing.l).semantics { heading() },
                )
                body(Modifier)
            }
        }
    }
}

@Composable
private fun message(r: CodeLoad): String? =
    when (r) {
        is CodeLoad.Loaded -> null
        CodeLoad.BadCode -> stringResource(R.string.building_bad_code)
        CodeLoad.UnknownCode -> stringResource(R.string.building_unknown)
        CodeLoad.NoKey -> stringResource(R.string.building_no_key)
        CodeLoad.Unreachable -> stringResource(R.string.building_unreachable)
    }

/**
 * The camera reading QR codes: a frame every [UiConfig.qrScanPeriodMs] goes to
 * ML Kit on the frame worker; the first code that parses as a location code
 * is handed to [onCode] once.
 */
@Composable
private fun QrScanner(
    cfg: UiConfig,
    modifier: Modifier,
    onCode: (String) -> Unit,
) {
    val context = LocalContext.current
    var granted by remember {
        mutableStateOf(context.checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED)
    }
    val ask = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted = it }
    Box(modifier.fillMaxSize()) {
        if (!granted) {
            Column(Modifier.padding(Spacing.l), verticalArrangement = Arrangement.spacedBy(Spacing.m)) {
                Text(stringResource(R.string.diag_camera_needed))
                Button({ ask.launch(Manifest.permission.CAMERA) }, Modifier.heightIn(min = LocalDimens.current.touchTarget)) {
                    Text(stringResource(R.string.diag_allow_camera))
                }
            }
            return@Box
        }
        WithAr { ar -> ScanFrames(ar, cfg, onCode) }
        Surface(Modifier.align(Alignment.BottomCenter).padding(Spacing.l), shape = MaterialTheme.shapes.medium) {
            Text(stringResource(R.string.building_scan_hint), Modifier.padding(Spacing.m))
        }
    }
}

@Composable
private fun ScanFrames(
    ar: ArSession,
    cfg: UiConfig,
    onCode: (String) -> Unit,
) {
    val found = remember { MutableStateFlow<String?>(null) }
    LaunchedEffect(found) { found.collect { c -> c?.let(onCode) } }
    DisposableEffect(ar) {
        val scanner = CodeScanner()
        val capture = QueryCapture(ar.cfg.capture)
        val busy = AtomicBoolean(false)
        var last = 0L
        ar.frameListener = { frame, record ->
            val now = record.tNs
            if (found.value == null && !busy.get() && now - last >= cfg.qrScanPeriodMs * NS_PER_MS) {
                last = now
                capture.grab(frame)?.let { planes ->
                    busy.set(true)
                    val rotation = ar.imageRotationDeg()
                    ar.frameWorker.execute {
                        try {
                            val k = scaleFactor(maxOf(planes.width, planes.height), cfg.qrScanLongSide)
                            scanner
                                .scan(
                                    planes.toNv21(k),
                                    rotation,
                                ).firstNotNullOfOrNull { parseLocationCode(it) }
                                ?.let { found.value = it }
                        } catch (_: Exception) {
                            // A frame that fails to scan is skipped.
                        } finally {
                            busy.set(false)
                        }
                    }
                }
            }
        }
        onDispose {
            ar.frameListener = null
            scanner.close()
        }
    }
}

private const val NS_PER_MS = 1_000_000L

private val BIG_BUTTON = 56.dp
