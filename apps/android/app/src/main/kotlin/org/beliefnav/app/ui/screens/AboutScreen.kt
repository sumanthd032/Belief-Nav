package org.beliefnav.app.ui.screens

import android.widget.Toast
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import org.beliefnav.app.R
import org.beliefnav.app.ui.theme.LocalDimens
import org.beliefnav.app.ui.theme.Spacing

/** About (UX.md 5.7): version, map version, licences; seven taps on the version unlock the developer menu. */
@Composable
fun AboutScreen(
    mapVersion: String?,
    developerUnlocked: Boolean,
    taps: Int,
    onUnlock: () -> Unit,
    onDeveloper: () -> Unit,
    onBack: () -> Unit,
) {
    val context = LocalContext.current
    val version =
        remember {
            context.packageManager
                .getPackageInfo(context.packageName, 0)
                .versionName
                .orEmpty()
        }
    var count by remember { mutableIntStateOf(0) }
    val unlocked = stringResource(R.string.about_dev_unlocked)
    ScreenScaffold(stringResource(R.string.title_about), onBack) { padding ->
        Column(
            Modifier
                .fillMaxSize()
                .padding(padding)
                .verticalScroll(rememberScrollState())
                .padding(Spacing.l),
            verticalArrangement = Arrangement.spacedBy(Spacing.m),
        ) {
            Text(stringResource(R.string.app_name), style = MaterialTheme.typography.headlineMedium)
            Text(
                stringResource(R.string.about_version, version),
                Modifier.fillMaxWidth().heightIn(min = LocalDimens.current.touchTarget).clickableRow {
                    count++
                    if (count >= taps && !developerUnlocked) {
                        onUnlock()
                        Toast.makeText(context, unlocked, Toast.LENGTH_SHORT).show()
                    }
                },
            )
            mapVersion?.let { Text(stringResource(R.string.about_map, it)) }
            Text(stringResource(R.string.privacy_summary))
            Text(stringResource(R.string.about_licences))
            Text(stringResource(R.string.about_arcore))
            if (developerUnlocked) {
                Text(
                    stringResource(R.string.title_developer),
                    Modifier.fillMaxWidth().heightIn(min = LocalDimens.current.touchTarget).clickableRow(onDeveloper),
                    color = MaterialTheme.colorScheme.primary,
                )
            }
        }
    }
}
