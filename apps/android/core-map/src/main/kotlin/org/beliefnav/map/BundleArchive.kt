package org.beliefnav.map

import java.io.ByteArrayInputStream
import java.io.File
import java.util.zip.ZipInputStream

/**
 * A downloaded client bundle (the zip of `GET /v1/buildings/{id}/bundle`,
 * docs/08 §9) unpacked into a folder and loaded with [BundleLoader]. The
 * files go to a sibling folder first and replace [dir] only once every hash
 * has been checked, so a broken download never leaves a half-written map.
 */
object BundleArchive {
    fun install(
        bytes: ByteArray,
        dir: File,
    ): BuildingMap {
        val staging = File(dir.parentFile, dir.name + ".part")
        staging.deleteRecursively()
        staging.mkdirs()
        try {
            unpack(bytes, staging)
            val map = BundleLoader.load(staging)
            dir.deleteRecursively()
            if (!staging.renameTo(dir)) throw BundleException("could not move the bundle into $dir")
            return map
        } finally {
            staging.deleteRecursively()
        }
    }

    /** Writes the zip's files under [dir]; an entry that would land outside it is refused. */
    fun unpack(
        bytes: ByteArray,
        dir: File,
    ) {
        val root = dir.canonicalFile
        ZipInputStream(ByteArrayInputStream(bytes)).use { zip ->
            var entry = zip.nextEntry
            if (entry == null) throw BundleException("the bundle is not a zip or is empty")
            while (entry != null) {
                val target = File(root, entry.name).canonicalFile
                if (!target.toPath().startsWith(root.toPath()) || target == root) {
                    throw BundleException("bundle entry ${entry.name} leaves the bundle folder")
                }
                if (entry.isDirectory) {
                    target.mkdirs()
                } else {
                    target.parentFile.mkdirs()
                    target.outputStream().use { zip.copyTo(it) }
                }
                entry = zip.nextEntry
            }
        }
    }
}
