package org.beliefnav.map

import kotlinx.serialization.KSerializer
import org.beliefnav.contracts.ContractJson
import org.beliefnav.contracts.map.BundleManifest
import org.beliefnav.contracts.map.ClientCalibration
import org.beliefnav.contracts.map.NavGraph
import org.beliefnav.contracts.map.PublicPlaceSet
import org.beliefnav.contracts.map.TextAnchorSet
import org.beliefnav.contracts.map.ViewSignatureSet
import org.beliefnav.contracts.map.WifiFingerprintSet
import java.io.File
import java.security.MessageDigest

class BundleException(
    message: String,
) : IllegalStateException(message)

/**
 * Loads an unpacked client bundle (docs/08 §9) from a folder, checking every
 * file against the manifest's SHA-256 and every file's map version. The view
 * signatures are read in their JSON form; Wi-Fi fingerprints and public places
 * are optional.
 */
object BundleLoader {
    fun load(dir: File): BuildingMap {
        val manifest = read(dir, "manifest.json", BundleManifest.serializer())
        manifest.files.forEach { (name, hash) ->
            val f = File(dir, name)
            if (!f.isFile) throw BundleException("bundle file $name is missing")
            if (sha256(f.readBytes()) != hash) throw BundleException("bundle file $name does not match its hash")
        }
        val nav = read(dir, "nav_graph.json", NavGraph.serializer())
        val anchors = read(dir, "text_anchors.json", TextAnchorSet.serializer())
        val calibration = read(dir, "calibration_client.json", ClientCalibration.serializer())
        val signatures = readOptional(dir, "view_signatures.json", ViewSignatureSet.serializer())
        val wifi = readOptional(dir, "wifi_fingerprints.json", WifiFingerprintSet.serializer())
        val places = readOptional(dir, "poi_public.json", PublicPlaceSet.serializer())
        val versions =
            listOfNotNull(
                nav.mapVersion,
                anchors.mapVersion,
                calibration.mapVersion,
                signatures?.mapVersion,
                wifi?.mapVersion,
                places?.mapVersion,
            ).toSet()
        if (versions != setOf(manifest.mapVersion)) throw BundleException("bundle files disagree on the map version: $versions")
        return BuildingMap(nav, anchors, signatures, wifi, calibration, places)
    }

    private fun <T> read(
        dir: File,
        name: String,
        serializer: KSerializer<T>,
    ): T = ContractJson.decodeFromString(serializer, File(dir, name).readText())

    private fun <T> readOptional(
        dir: File,
        name: String,
        serializer: KSerializer<T>,
    ): T? = File(dir, name).takeIf { it.isFile }?.let { ContractJson.decodeFromString(serializer, it.readText()) }

    fun sha256(bytes: ByteArray): String = MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }
}
