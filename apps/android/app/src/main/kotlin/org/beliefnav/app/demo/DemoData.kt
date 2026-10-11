package org.beliefnav.app.demo

import android.content.Context
import android.content.res.AssetManager
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.beliefnav.contracts.ContractJson
import org.beliefnav.contracts.eventlog.Event
import org.beliefnav.contracts.eventlog.EventLog
import org.beliefnav.contracts.eventlog.UserAction
import org.beliefnav.contracts.eventlog.UserActionKind
import org.beliefnav.contracts.map.SceneGraph
import org.beliefnav.map.BuildingMap
import org.beliefnav.map.BundleLoader
import java.io.File

/**
 * The demo data shipped in the app's assets: the synthetic PJ bundle and one
 * simulated walk (S4.3). Clearly synthetic; the real bundle comes from Step 7.
 */
class DemoData(
    val map: BuildingMap,
    val scene: SceneGraph,
    val walk: List<Event>,
) {
    /** The destination the recorded walk was heading for. */
    val walkDestination: String? =
        walk.filterIsInstance<UserAction>().firstOrNull { it.action == UserActionKind.DESTINATION_SELECTED }?.value

    companion object {
        private const val BUNDLE = "demo/bundle"
        private const val WALK = "demo/walk.jsonl"

        suspend fun load(context: Context): DemoData =
            withContext(Dispatchers.IO) {
                val dir = File(context.noBackupFilesDir, "demo-bundle")
                dir.deleteRecursively()
                copyAssets(context.assets, BUNDLE, dir)
                val map = BundleLoader.load(dir)
                val scene = ContractJson.decodeFromString(SceneGraph.serializer(), File(dir, "scene_graph.json").readText())
                val walk =
                    context.assets
                        .open(WALK)
                        .bufferedReader()
                        .use { EventLog.parse(it.readText()) }
                DemoData(map, scene, walk)
            }

        private fun copyAssets(
            assets: AssetManager,
            path: String,
            to: File,
        ) {
            val children = assets.list(path).orEmpty()
            if (children.isEmpty()) {
                to.parentFile?.mkdirs()
                assets.open(path).use { input -> to.outputStream().use { input.copyTo(it) } }
                return
            }
            to.mkdirs()
            for (c in children) copyAssets(assets, "$path/$c", File(to, c))
        }
    }
}
