package org.beliefnav.app.live

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import org.beliefnav.contracts.ContractJson
import org.beliefnav.map.BuildingMap
import org.beliefnav.map.BundleArchive
import org.beliefnav.map.BundleLoader
import org.beliefnav.net.LocalizeClient
import java.io.File

/** A building kept on the phone: its id, display name and the code it was loaded with (D-0185). */
@Serializable
data class SavedBuilding(
    @SerialName("building_id") val buildingId: String,
    val name: String,
    val code: String? = null,
)

/**
 * The buildings' map bundles on the phone (D-0132, PRODUCT.md §4): per
 * building one version under `<root>/maps/<building>/<map_version>`, replaced
 * when the server has a newer one, and `building.json` with its name. The
 * installed maps stay usable off campus, where the server is out of reach
 * (D-0177).
 */
class MapStore(
    root: File,
) {
    private val dir = File(root, MAPS_DIR)

    private fun buildingDir(buildingId: String) = File(dir, buildingId)

    /** Every building with an installed map, by name. */
    fun buildings(): List<SavedBuilding> =
        dir
            .listFiles()
            ?.filter { b -> b.isDirectory && b.listFiles()?.any { it.isDirectory } == true }
            ?.map { saved(it.name) }
            ?.sortedBy { it.name }
            .orEmpty()

    /** The building's record; a map installed before records existed reads as its id. */
    fun saved(buildingId: String): SavedBuilding {
        val f = File(buildingDir(buildingId), RECORD)
        return runCatching { ContractJson.decodeFromString(SavedBuilding.serializer(), f.readText()) }.getOrNull()
            ?: SavedBuilding(buildingId, buildingId)
    }

    /** The installed map of [buildingId], or null when there is none or it fails its hash checks. */
    fun installed(buildingId: String): BuildingMap? =
        buildingDir(buildingId)
            .listFiles()
            ?.filter { it.isDirectory }
            ?.maxByOrNull { it.lastModified() }
            ?.let { runCatching { BundleLoader.load(it) }.getOrNull() }

    /**
     * Downloads the current bundle of [buildingId], checks and installs it,
     * and removes older versions. [record] names the building; without one
     * the existing record is kept.
     */
    fun download(
        client: LocalizeClient,
        buildingId: String,
        record: SavedBuilding? = null,
    ): Pair<BuildingMap, MapDownload> {
        val t0 = System.nanoTime()
        val info = client.building(buildingId)
        val bytes = client.bundle(info)
        val bdir = buildingDir(buildingId)
        val map = BundleArchive.install(bytes, File(bdir, info.mapVersion))
        bdir.listFiles()?.filter { it.isDirectory && it.name != info.mapVersion }?.forEach { it.deleteRecursively() }
        record?.let { File(bdir, RECORD).writeText(ContractJson.encodeToString(SavedBuilding.serializer(), it)) }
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

    /**
     * Copies the installed map of [buildingId] (the bundle's JSON files, no
     * images) into [dest]/map-<version> for checks on a computer; returns the
     * folder, or null without an installed map.
     */
    fun export(
        buildingId: String,
        dest: File,
    ): File? {
        val dir = buildingDir(buildingId).listFiles()?.filter { it.isDirectory }?.maxByOrNull { it.lastModified() } ?: return null
        val out = File(dest, "map-${dir.name}")
        out.deleteRecursively()
        return out.takeIf { dir.copyRecursively(it, overwrite = true) }
    }

    /** Forgets a building and its map. */
    fun remove(buildingId: String) {
        buildingDir(buildingId).deleteRecursively()
    }

    companion object {
        /** The MVP building (PRODUCT.md, D-0099): the Developer live test downloads it by id. */
        const val BUILDING = "bmsce_pj"
        private const val MAPS_DIR = "maps"
        private const val RECORD = "building.json"
        private const val NS_PER_MS = 1e6
    }
}
