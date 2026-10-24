package org.beliefnav.app.live

import org.beliefnav.map.BuildingMap
import org.beliefnav.map.BundleArchive
import org.beliefnav.map.BundleLoader
import org.beliefnav.net.LocalizeClient
import java.io.File

/**
 * The building's map bundle on the phone (D-0132): one version under
 * `<root>/maps/<building>/<map_version>`, replaced when the server has a newer
 * one. The installed map stays usable off campus, where the server is out of
 * reach (D-0177).
 */
class MapStore(
    root: File,
    val buildingId: String = BUILDING,
) {
    private val dir = File(root, "$MAPS_DIR/$buildingId")

    /** The installed map, or null when there is none or it fails its hash checks. */
    fun installed(): BuildingMap? =
        dir
            .listFiles()
            ?.filter { it.isDirectory }
            ?.maxByOrNull { it.lastModified() }
            ?.let { runCatching { BundleLoader.load(it) }.getOrNull() }

    /** Downloads the current bundle, checks and installs it, and removes older versions. */
    fun download(client: LocalizeClient): Pair<BuildingMap, MapDownload> {
        val t0 = System.nanoTime()
        val info = client.building(buildingId)
        val bytes = client.bundle(info)
        val map = BundleArchive.install(bytes, File(dir, info.mapVersion))
        dir.listFiles()?.filter { it.name != info.mapVersion }?.forEach { it.deleteRecursively() }
        val download =
            MapDownload(
                info.mapVersion,
                bytes.size,
                info.bundleSha256,
                (System.nanoTime() - t0) / NS_PER_MS,
                map.floors,
                map.places?.places?.size ?: 0,
            )
        return map to download
    }

    companion object {
        /** The MVP building (PRODUCT.md, D-0099). */
        const val BUILDING = "bmsce_pj"
        private const val MAPS_DIR = "maps"
        private const val NS_PER_MS = 1e6
    }
}
