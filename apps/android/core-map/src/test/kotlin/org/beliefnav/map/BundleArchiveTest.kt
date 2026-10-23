package org.beliefnav.map

import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertFalse
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test
import org.junit.jupiter.api.assertThrows
import java.io.ByteArrayOutputStream
import java.io.File
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream
import kotlin.io.path.createTempDirectory

class BundleArchiveTest {
    private val fixture = File(System.getProperty("beliefnav.fixtures"), "buildings/pj_sim_worst")

    /** The fixture bundle zipped the way the server does: flat names, floors/ as a prefix. */
    private fun zipOf(
        dir: File,
        change: (String, ByteArray) -> ByteArray = { _, b -> b },
        extra: Map<String, ByteArray> = emptyMap(),
    ): ByteArray {
        val out = ByteArrayOutputStream()
        ZipOutputStream(out).use { z ->
            dir
                .walkTopDown()
                .filter { it.isFile }
                .sortedBy { it.relativeTo(dir).invariantSeparatorsPath }
                .forEach { f ->
                    val name = f.relativeTo(dir).invariantSeparatorsPath
                    z.putNextEntry(ZipEntry(name))
                    z.write(change(name, f.readBytes()))
                    z.closeEntry()
                }
            extra.forEach { (name, bytes) ->
                z.putNextEntry(ZipEntry(name))
                z.write(bytes)
                z.closeEntry()
            }
        }
        return out.toByteArray()
    }

    @Test
    fun `a bundle installs and loads like the folder it came from`() {
        val dir = File(createTempDirectory().toFile(), "map")
        val map = BundleArchive.install(zipOf(fixture), dir)
        assertEquals(BundleLoader.load(fixture).floors, map.floors)
        assertTrue(File(dir, "manifest.json").isFile)
        assertFalse(File(dir.parentFile, "map.part").exists())
    }

    @Test
    fun `a file that fails its hash leaves the installed map untouched`() {
        val dir = File(createTempDirectory().toFile(), "map")
        BundleArchive.install(zipOf(fixture), dir)
        val before = File(dir, "nav_graph.json").readText()
        val broken = zipOf(fixture, { name, b -> if (name == "nav_graph.json") b + ' '.code.toByte() else b })
        assertThrows<BundleException> { BundleArchive.install(broken, dir) }
        assertEquals(before, File(dir, "nav_graph.json").readText())
        assertFalse(File(dir.parentFile, "map.part").exists())
    }

    @Test
    fun `an entry that climbs out of the folder is refused`() {
        val parent = createTempDirectory().toFile()
        val evil = zipOf(fixture, extra = mapOf("../outside.txt" to byteArrayOf(1)))
        assertThrows<BundleException> { BundleArchive.install(evil, File(parent, "map")) }
        assertFalse(File(parent, "outside.txt").exists())
    }

    @Test
    fun `bytes that are not a zip are refused`() {
        val dir = File(createTempDirectory().toFile(), "map")
        assertThrows<BundleException> { BundleArchive.install("not a zip".toByteArray(), dir) }
    }
}
