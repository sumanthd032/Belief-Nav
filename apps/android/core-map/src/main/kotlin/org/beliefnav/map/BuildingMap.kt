package org.beliefnav.map

import org.beliefnav.contracts.map.ClientCalibration
import org.beliefnav.contracts.map.EdgeKind
import org.beliefnav.contracts.map.NavEdge
import org.beliefnav.contracts.map.NavGraph
import org.beliefnav.contracts.map.NavNode
import org.beliefnav.contracts.map.NavNodeKind
import org.beliefnav.contracts.map.PlaceFingerprint
import org.beliefnav.contracts.map.PublicPlaceSet
import org.beliefnav.contracts.map.TextAnchor
import org.beliefnav.contracts.map.TextAnchorSet
import org.beliefnav.contracts.map.ViewSignature
import org.beliefnav.contracts.map.ViewSignatureSet
import org.beliefnav.contracts.map.WifiFingerprintSet
import org.beliefnav.frames.Vec3
import org.beliefnav.frames.viewDirection
import kotlin.math.abs
import kotlin.math.acos
import kotlin.math.hypot
import kotlin.math.max
import kotlin.math.sqrt

/** A walkable corridor or doorway piece on one floor: a segment with a width. */
data class WalkSegment(
    val a: Vec3,
    val b: Vec3,
    val halfWidth: Double,
)

/** A view that looks like another one: its node, heading bin and descriptor similarity. */
data class LookAlike(
    val node: String,
    val bin: Int,
    val similarity: Double,
)

private data class LookAlikeQuery(
    val minSimilarity: Double,
    val maxCount: Int,
    val exclusionM: Double,
)

/**
 * Where a lift from one door lets people out on [floor]: at [position], facing
 * out as door [door] does (D-0195).
 */
data class LiftLanding(
    val floor: Int,
    val position: Vec3,
    val door: String,
)

/**
 * A building as the phone sees it: the client bundle (docs/08 §9) with the
 * lookups the engine needs. All positions are in the map frame M.
 */
class BuildingMap(
    val nav: NavGraph,
    val anchors: TextAnchorSet,
    val signatures: ViewSignatureSet?,
    val wifi: WifiFingerprintSet?,
    val calibration: ClientCalibration,
    val places: PublicPlaceSet?,
) {
    val mapVersion: String get() = nav.mapVersion
    val buildingId: String get() = nav.buildingId

    val nodes: Map<String, NavNode> = nav.nodes.associateBy { it.id }

    val floors: List<Int> = nav.floors.sorted()

    /** Height of each floor's walking surface: the median height of its nodes. */
    val floorY: Map<Int, Double> =
        floors.associateWith { f ->
            val ys =
                nav.nodes
                    .filter { it.floor == f }
                    .map { it.xyz[1] }
                    .sorted()
            if (ys.isEmpty()) 0.0 else ys[ys.size / 2]
        }

    /** Typical height between consecutive floors. */
    val floorHeight: Double =
        floors
            .zipWithNext { a, b -> (floorY.getValue(b) - floorY.getValue(a)) / (b - a) }
            .sorted()
            .let { if (it.isEmpty()) DEFAULT_FLOOR_HEIGHT_M else it[it.size / 2] }

    val headingBins: Int = signatures?.headingBins ?: DEFAULT_HEADING_BINS

    private val placesByFloor: Map<Int, List<NavNode>> =
        nav.nodes
            .filter { it.kind == NavNodeKind.CORRIDOR || it.kind == NavNodeKind.JUNCTION }
            .groupBy { it.floor }

    private val signatureIndex: Map<Pair<String, Int>, ViewSignature> =
        signatures?.signatures?.associateBy { it.node to it.bin }.orEmpty()

    private val descriptorCache = HashMap<Pair<String, Int>, DoubleArray>()

    private val fingerprints: Map<String, PlaceFingerprint> =
        wifi?.fingerprints?.associateBy { it.placeNode }.orEmpty()

    val anchorsById: Map<String, TextAnchor> = anchors.anchors.associateBy { it.id }

    /** Anchors grouped by canonical text, for OCR matching. */
    val anchorsByText: Map<String, List<TextAnchor>> = anchors.anchors.groupBy { TextMatch.canonical(it.textNorm) }

    // Walkable pieces per floor. Stairs and lift edges count on both of their
    // floors, so a person on a staircase is not "outside" the building.
    private val segments: Map<Int, List<WalkSegment>> =
        nav.edges
            .flatMap { e ->
                val floorsOfEdge = setOf(nodes.getValue(e.u).floor, nodes.getValue(e.v).floor)
                floorsOfEdge.map { it to segment(e) }
            }.groupBy({ it.first }, { it.second })

    /** Every lift door per floor: the PJ block has two shafts per floor (D-0061, D-0076). */
    val liftDoors: Map<Int, List<NavNode>> = nav.nodes.filter { it.kind == NavNodeKind.LIFT }.groupBy { it.floor }

    private val liftLinks: Map<String, List<String>> =
        nav.edges
            .filter { it.kind == EdgeKind.LIFT }
            .flatMap { listOf(it.u to it.v, it.v to it.u) }
            .groupBy({ it.first }, { it.second })

    /**
     * The doors of the shaft of [doorId]: it and every door its lift edges
     * reach. A door without lift edges (maps whose graph links floors by stairs
     * only) takes, on every other floor, the nearest lift door within
     * [stackRadiusM] horizontally: the door stacked above or below it.
     */
    fun liftShaft(
        doorId: String,
        stackRadiusM: Double,
    ): Set<String> {
        val seen = linkedSetOf(doorId)
        if (liftLinks[doorId].isNullOrEmpty()) {
            val door = nodes.getValue(doorId)
            for ((floor, doors) in liftDoors) {
                if (floor == door.floor) continue
                doors
                    .map { it to hypot(it.xyz[0] - door.xyz[0], it.xyz[2] - door.xyz[2]) }
                    .filter { it.second <= stackRadiusM }
                    .minByOrNull { it.second }
                    ?.let { seen += it.first.id }
            }
            return seen
        }
        val todo = ArrayDeque(listOf(doorId))
        while (todo.isNotEmpty()) for (n in liftLinks[todo.removeFirst()].orEmpty()) if (seen.add(n)) todo.addLast(n)
        return seen
    }

    /**
     * Where the lift of [doorId] stops, one landing per floor (D-0195): the
     * shaft's door (doors stacked within [stackRadiusM]) on each floor it has
     * one; on any other floor, the walkable point nearest the spot straight
     * above or below the door, when within [landingRadiusM] (maps that miss a
     * floor's lift doors, or whose corridor there was not walked).
     */
    fun liftLandings(
        doorId: String,
        stackRadiusM: Double,
        landingRadiusM: Double,
    ): List<LiftLanding> {
        val door = nodes.getValue(doorId)
        val out =
            liftShaft(doorId, stackRadiusM)
                .map { nodes.getValue(it) }
                .groupBy { it.floor }
                .map { (f, ds) ->
                    ds.minBy { hypot(it.xyz[0] - door.xyz[0], it.xyz[2] - door.xyz[2]) }.let { LiftLanding(f, position(it), it.id) }
                }.toMutableList()
        for (f in floors) {
            if (out.any { it.floor == f }) continue
            nearestWalkable(Vec3(door.xyz[0], floorY.getValue(f), door.xyz[2]), f)
                ?.takeIf { hypot(it.x - door.xyz[0], it.z - door.xyz[2]) <= landingRadiusM }
                ?.let { out += LiftLanding(f, it, doorId) }
        }
        return out.sortedBy { it.floor }
    }

    /** [p] itself inside the walkable space of [floor], else the nearest point of a corridor's centre line; null without any. */
    fun nearestWalkable(
        p: Vec3,
        floor: Int,
    ): Vec3? {
        val segs = segments[floor] ?: return null
        val s = segs.minByOrNull { max(0.0, pointSegmentDistance(p, it.a, it.b) - it.halfWidth) } ?: return null
        if (pointSegmentDistance(p, s.a, s.b) <= s.halfWidth) return p
        val abx = s.b.x - s.a.x
        val abz = s.b.z - s.a.z
        val len2 = abx * abx + abz * abz
        val t = if (len2 == 0.0) 0.0 else (((p.x - s.a.x) * abx + (p.z - s.a.z) * abz) / len2).coerceIn(0.0, 1.0)
        return Vec3(s.a.x + t * abx, p.y, s.a.z + t * abz)
    }

    /** Height of one storey: the smallest gap between consecutive floors; null for a one-floor map. */
    val storeyHeightM: Double? = floors.zipWithNext { a, b -> floorY.getValue(b) - floorY.getValue(a) }.minOrNull()

    /**
     * The floor a camera at height [y] stands on: within one storey above
     * that floor's walking surface. Null outside the mapped floors, and for a
     * one-floor map, where height says nothing about the floor.
     */
    fun floorAtHeight(y: Double): Int? {
        val storey = storeyHeightM ?: return null
        return floors.firstOrNull { f -> floorY.getValue(f).let { y >= it && y < it + storey } }
    }

    val stairsNodes: Map<Int, List<NavNode>> = nav.nodes.filter { it.kind == NavNodeKind.STAIRS }.groupBy { it.floor }

    fun position(node: NavNode): Vec3 = Vec3(node.xyz[0], node.xyz[1], node.xyz[2])

    fun position(nodeId: String): Vec3 = position(nodes.getValue(nodeId))

    /** The floor whose walking surface is nearest to height [y]. */
    fun floorOfHeight(y: Double): Int = floors.minBy { abs(floorY.getValue(it) - y) }

    /** The floor a camera at height [y] stands on: the highest walking surface below it. */
    fun floorOfCamera(y: Double): Int = floors.lastOrNull { floorY.getValue(it) <= y } ?: floors.first()

    /** Nearest corridor place on [floor], by horizontal distance. */
    fun nearestPlace(
        p: Vec3,
        floor: Int,
    ): NavNode? = placesByFloor[floor]?.minByOrNull { hypot(it.xyz[0] - p.x, it.xyz[2] - p.z) }

    fun signature(
        node: String,
        bin: Int,
    ): ViewSignature? = signatureIndex[node to bin]

    /** Unit-length descriptor of a view signature. */
    fun descriptor(
        node: String,
        bin: Int,
    ): DoubleArray? {
        val key = node to bin
        descriptorCache[key]?.let { return it }
        val s = signatureIndex[key] ?: return null
        val v = s.descriptor.map { it.toDouble() }.toDoubleArray()
        val n = sqrt(v.sumOf { it * it })
        if (n > 0.0) for (i in v.indices) v[i] /= n
        descriptorCache[key] = v
        return v
    }

    fun fingerprint(placeNode: String): PlaceFingerprint? = fingerprints[placeNode]

    private var lookAlikeTable: Pair<LookAlikeQuery, Map<Pair<String, Int>, List<LookAlike>>>? = null

    /**
     * Views that look like the view at ([node], [bin]) (docs/07 §3.3): the
     * descriptors of the bundle's view signatures have cosine similarity at
     * least [minSimilarity], and the view is on another floor or farther than
     * [exclusionM] on the same floor. At most [maxCount], most similar first.
     * The table is built once per query setting.
     */
    fun lookAlikes(
        node: String,
        bin: Int,
        minSimilarity: Double,
        maxCount: Int,
        exclusionM: Double,
    ): List<LookAlike> {
        val q = LookAlikeQuery(minSimilarity, maxCount, exclusionM)
        val table = lookAlikeTable?.takeIf { it.first == q }?.second ?: buildLookAlikes(q).also { lookAlikeTable = q to it }
        return table[node to bin] ?: emptyList()
    }

    private fun buildLookAlikes(q: LookAlikeQuery): Map<Pair<String, Int>, List<LookAlike>> {
        val sigs = signatures?.signatures ?: return emptyMap()
        val vecs = sigs.map { descriptor(it.node, it.bin)!! }
        val at = sigs.map { nodes.getValue(it.node) }
        val out = HashMap<Pair<String, Int>, List<LookAlike>>()
        for (i in sigs.indices) {
            val found = ArrayList<LookAlike>()
            for (j in sigs.indices) {
                if (i == j) continue
                val near = at[i].floor == at[j].floor && hypot(at[i].xyz[0] - at[j].xyz[0], at[i].xyz[2] - at[j].xyz[2]) <= q.exclusionM
                if (near) continue
                var sim = 0.0
                for (k in vecs[i].indices) sim += vecs[i][k] * vecs[j][k]
                if (sim >= q.minSimilarity) found += LookAlike(sigs[j].node, sigs[j].bin, sim)
            }
            if (found.isNotEmpty()) {
                out[sigs[i].node to sigs[i].bin] = found.sortedByDescending { it.similarity }.take(q.maxCount)
            }
        }
        return out
    }

    /**
     * Anchors on [floor] that a camera at [eye] looking along [heading] can
     * read: within the anchor's legibility range times [rangeScale], inside the
     * half field of view, and facing the camera (docs/07 §3.4a).
     */
    fun visibleAnchors(
        eye: Vec3,
        heading: Double,
        floor: Int,
        rangeScale: Double,
        halfFovRad: Double,
        maxFacingRad: Double,
    ): List<TextAnchor> {
        val look = viewDirection(heading)
        return anchors.anchors.filter { a ->
            if (a.floor != floor) return@filter false
            val to = Vec3(a.xyz[0] - eye.x, a.xyz[1] - eye.y, a.xyz[2] - eye.z)
            val dist = to.norm()
            if (dist == 0.0 || dist > a.legibilityM * rangeScale) return@filter false
            val u = to * (1.0 / dist)
            if (acos((u dot look).coerceIn(-1.0, 1.0)) > halfFovRad) return@filter false
            val normal = Vec3(a.normal[0], a.normal[1], a.normal[2])
            acos((-(u dot normal)).coerceIn(-1.0, 1.0)) <= maxFacingRad
        }
    }

    /** How far outside walkable space a point on [floor] is (0 inside). */
    fun outsideDistance(
        p: Vec3,
        floor: Int,
    ): Double {
        val segs = segments[floor] ?: return 0.0
        return segs.minOf { max(0.0, pointSegmentDistance(p, it.a, it.b) - it.halfWidth) }
    }

    private fun segment(e: NavEdge): WalkSegment = WalkSegment(position(e.u), position(e.v), e.widthM / 2.0)

    companion object {
        const val DEFAULT_FLOOR_HEIGHT_M = 3.6
        const val DEFAULT_HEADING_BINS = 8

        /** Horizontal (x, z) distance from [p] to the segment [a]-[b]. */
        fun pointSegmentDistance(
            p: Vec3,
            a: Vec3,
            b: Vec3,
        ): Double {
            val abx = b.x - a.x
            val abz = b.z - a.z
            val len2 = abx * abx + abz * abz
            val t = if (len2 == 0.0) 0.0 else (((p.x - a.x) * abx + (p.z - a.z) * abz) / len2).coerceIn(0.0, 1.0)
            return hypot(p.x - (a.x + t * abx), p.z - (a.z + t * abz))
        }
    }
}
