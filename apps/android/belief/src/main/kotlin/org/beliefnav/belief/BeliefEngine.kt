package org.beliefnav.belief

import org.beliefnav.belief.linalg.Mat
import org.beliefnav.contracts.belief.BeliefSummary
import org.beliefnav.contracts.belief.Gaussian4
import org.beliefnav.contracts.belief.Hypothesis
import org.beliefnav.contracts.belief.HypothesisSource
import org.beliefnav.contracts.belief.IntegrityFlag
import org.beliefnav.contracts.belief.Pose4Msg
import org.beliefnav.contracts.config.BeliefConfig
import org.beliefnav.contracts.eventlog.ArPose
import org.beliefnav.contracts.eventlog.Event
import org.beliefnav.contracts.eventlog.LocalizeResult
import org.beliefnav.contracts.eventlog.LocalizeSent
import org.beliefnav.contracts.eventlog.MotionEvent
import org.beliefnav.contracts.eventlog.MotionKind
import org.beliefnav.contracts.eventlog.OcrResult
import org.beliefnav.contracts.eventlog.SessionStart
import org.beliefnav.contracts.eventlog.TrackingChange
import org.beliefnav.contracts.eventlog.TrackingState
import org.beliefnav.contracts.eventlog.UserAction
import org.beliefnav.contracts.eventlog.UserActionKind
import org.beliefnav.contracts.eventlog.WifiScan
import org.beliefnav.contracts.map.EdgeKind
import org.beliefnav.contracts.map.NavNode
import org.beliefnav.frames.Se3
import org.beliefnav.frames.Vec3
import org.beliefnav.frames.headingBin
import org.beliefnav.frames.rotY
import org.beliefnav.frames.viewHeading
import org.beliefnav.frames.wrapAngle
import org.beliefnav.frames.yawOf
import org.beliefnav.map.BuildingMap
import org.beliefnav.map.LiftLanding
import org.beliefnav.map.LookAlike
import org.beliefnav.map.TextMatch
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.atan2
import kotlin.math.cos
import kotlin.math.exp
import kotlin.math.hypot
import kotlin.math.ln
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sin
import kotlin.math.sqrt

/** One belief component: a 4-DoF alignment hypothesis with a log weight. */
class Component(
    val id: Int,
    var g: Gauss4,
    var logW: Double,
    val bornTs: Long,
    var lastSupportTs: Long,
    val source: HypothesisSource,
) {
    /** Where this component puts the camera at the latest AR pose. */
    var view: CameraView? = null
}

/** The camera as seen through one component. */
data class CameraView(
    val eye: Vec3,
    val heading: Double,
    val floor: Int,
    val place: String?,
)

/**
 * The aliasing-aware multi-hypothesis belief (docs/07 §3): a Gaussian mixture
 * of 4-DoF alignments, each with a floor, updated by server fixes and by
 * text, Wi-Fi, motion, map-matching and user-answer evidence, fused
 * log-linearly. It reads events in time order and never looks at ground
 * truth.
 */
class BeliefEngine(
    val map: BuildingMap,
    val cfg: BeliefConfig = BeliefConfig(),
) {
    private val comps = ArrayList<Component>()
    val components: List<Component> get() = comps
    private var nextId = 1

    var anchor: Anchor? = null
        private set
    var lastPose: Se3? = null
        private set
    private val poses = ArrayDeque<Pair<Long, Se3>>()
    private val pending = HashMap<String, Se3>()
    private var tracking = TrackingState.TRACKING
    private var pendingLift: MotionEvent? = null
    private var floorsBeforeLift: Map<Int, Double> = emptyMap()
    private var floorsBeforeLiftNs: Long? = null
    private var lastMapCheckNs: Long? = null
    var lastSupportNs: Long? = null
        private set
    var nowNs: Long = 0
        private set

    private val gateD2 = ChiSquare.quantile4(cfg.filter.mahalanobisGateProb)
    private val ellipseChi2 = ChiSquare.quantile2(cfg.commit.ellipseProb)
    private val gravityGate = Math.toRadians(cfg.filter.gravityGateDeg)
    private val halfFov = Math.toRadians(cfg.text.cameraHalfFovDeg)
    private val aliasSpread =
        Mat.diag(
            doubleArrayOf(
                cfg.mixture.aliasPosSdM * cfg.mixture.aliasPosSdM,
                cfg.mixture.aliasHeightSdM * cfg.mixture.aliasHeightSdM,
                cfg.mixture.aliasPosSdM * cfg.mixture.aliasPosSdM,
                Math.toRadians(cfg.mixture.aliasYawSdDeg).let { it * it },
            ),
        )
    private val maxFacing = Math.toRadians(cfg.text.maxFacingDeg)

    /**
     * One answer of the current tracking stretch (D-0178): the ARCore camera
     * height of its frame, and per hypothesis the floor it put the camera on
     * and its p_correct, with the base rate they were judged against.
     */
    private class PastAnswer(
        val tNs: Long,
        val cameraY: Double,
        val floors: List<Pair<Int, Double>>,
        val prior: Double,
    )

    // While ARCore tracks without a break, the alignment cannot jump by a
    // storey, so these answers weigh any hypothesis that moves the floor.
    private val history = ArrayDeque<PastAnswer>()
    private var lostSinceNs: Long? = null

    // Floor-deciding plate reads by their matched anchors: how many came and
    // when the last did, until they are confirmed and applied (S11.9, D-0191).
    private class PlateReads(
        var count: Int,
        var lastNs: Long,
        var applied: Boolean,
    )

    private val plateReads = HashMap<Set<String>, PlateReads>()

    fun onEvent(e: Event) {
        nowNs = max(nowNs, e.tNs)
        when (e) {
            is SessionStart -> reset()
            is ArPose -> onArPose(e)
            is TrackingChange -> onTracking(e)
            is LocalizeSent -> pending[e.requestId] = Se3.fromRowMajor(e.arFromCamGl.toDoubleArray())
            is LocalizeResult -> onFix(e)
            is OcrResult -> onOcr(e)
            is WifiScan -> onWifi(e)
            is MotionEvent -> onMotion(e)
            is UserAction -> onUser(e)
            else -> Unit
        }
    }

    private fun reset() {
        comps.clear()
        anchor = null
        lastPose = null
        poses.clear()
        pending.clear()
        tracking = TrackingState.TRACKING
        pendingLift = null
        floorsBeforeLift = emptyMap()
        floorsBeforeLiftNs = null
        lastSupportNs = null
        lastMapCheckNs = null
        history.clear()
        lostSinceNs = null
        plateReads.clear()
    }

    // Views and weights

    /** The camera under component [c] for the AR camera pose [arFromCamGl]. */
    fun cameraView(
        c: Component,
        arFromCamGl: Se3,
    ): CameraView {
        val anc = anchor ?: Anchor(arFromCamGl.translation)
        val x = c.g.mean
        val eye = rotY(x[3]) * anc.toAnchor(arFromCamGl.translation) + Vec3(x[0], x[1], x[2])
        val heading = wrapAngle(viewHeading(arFromCamGl.rotation) + x[3])
        val floor = map.floorOfCamera(eye.y)
        return CameraView(eye, heading, floor, map.nearestPlace(eye, floor)?.id)
    }

    /** Normalised weights after the floor temperature (docs/07 §3.4d). */
    fun weights(): DoubleArray {
        if (comps.isEmpty()) return DoubleArray(0)
        val t = cfg.fusion.floorTemperature
        val logs = DoubleArray(comps.size) { comps[it].logW / t }
        val m = logs.max()
        val w = DoubleArray(logs.size) { exp(logs[it] - m) }
        val s = w.sum()
        for (i in w.indices) w[i] /= s
        return w
    }

    fun entropyBits(): Double = weights().sumOf { if (it > 0.0) -it * ln(it) / LN2 else 0.0 }

    /** P(floor) from the components (tempered weights). */
    fun floorPosterior(): Map<Int, Double> {
        val w = weights()
        val out = HashMap<Int, Double>()
        comps.forEachIndexed { i, c -> c.view?.floor?.let { out[it] = (out[it] ?: 0.0) + w[i] } }
        return out
    }

    /** The committed component, or null (docs/07 §3.5). */
    fun committed(): Component? {
        val pose = lastPose ?: return null
        val anc = anchor ?: return null
        if (comps.isEmpty()) return null
        val w = weights()
        val i = w.indices.maxBy { w[it] }
        if (w[i] < cfg.commit.minWeight) return null
        return comps[i].takeIf { horizontalErrorM(it, pose, anc) <= cfg.commit.maxEllipseM }
    }

    /** Semi-major axis of the camera's 95% horizontal error ellipse under [c]. */
    fun horizontalErrorM(
        c: Component,
        pose: Se3,
        anc: Anchor,
    ): Double {
        val cov = Ekf4.cameraPosition(c.g, anc.toAnchor(pose.translation)).second
        val a = cov[0, 0]
        val b = cov[0, 2]
        val d = cov[2, 2]
        val lambdaMax = 0.5 * (a + d) + sqrt(0.25 * (a - d) * (a - d) + b * b)
        return sqrt(ellipseChi2 * lambdaMax)
    }

    private fun normalize() {
        if (comps.isEmpty()) return
        val m = comps.maxOf { it.logW }
        val s = comps.sumOf { exp(it.logW - m) }
        val z = m + ln(s)
        for (c in comps) c.logW -= z
    }

    /**
     * Normalise, prune, merge and cap the mixture (docs/07 §3.3, step 4). The
     * best component of each floor is never pruned and keeps at least
     * `floor_alternative_min_weight`, so look-alike floors stay represented
     * and a confuser updates its floor's component instead of spawning one.
     * That floor is lowered by what the tracking stretch's answers say against
     * the component (D-0178), so keeping a floor alive never erases the
     * history against it.
     */
    private fun tidy() {
        normalize()
        if (comps.isEmpty()) return
        val pruneLog = ln(cfg.mixture.pruneWeight)
        val protectedBefore = bestPerFloor()
        comps.removeAll { it !in protectedBefore && it.logW < pruneLog }
        mergeClose()
        val best = bestPerFloor()
        val ordered = best.sortedByDescending { it.logW } + comps.filter { it !in best }.sortedByDescending { it.logW }
        comps.clear()
        comps += ordered.take(cfg.mixture.maxHypotheses)
        normalize()
        val minLog = ln(cfg.mixture.floorAlternativeMinWeight)
        val top = comps.maxBy { it.logW }
        var raised = false
        for (c in bestPerFloor()) {
            val floorMin = minLog + min(0.0, floorHistoryShift(c.g, top))
            if (c.logW < floorMin) {
                c.logW = floorMin
                raised = true
            }
        }
        if (raised) normalize()
        comps.sortByDescending { it.logW }
    }

    private fun bestPerFloor(): Set<Component> =
        comps
            .groupBy { it.view?.floor }
            .values
            .map { group -> group.maxBy { it.logW } }
            .toSet()

    private fun mergeClose() {
        val pose = lastPose ?: return
        var merged = true
        while (merged) {
            merged = false
            loop@ for (i in comps.indices) {
                for (j in i + 1 until comps.size) {
                    val a = comps[i]
                    val b = comps[j]
                    val va = cameraView(a, pose)
                    val vb = cameraView(b, pose)
                    if (va.floor != vb.floor) continue
                    val dist = hypot(va.eye.x - vb.eye.x, va.eye.z - vb.eye.z)
                    val dYaw = abs(wrapAngle(a.g.mean[3] - b.g.mean[3]))
                    if (dist <= cfg.mixture.mergeDistanceM && dYaw <= Math.toRadians(cfg.mixture.mergeYawDeg)) {
                        comps[i] = mergePair(a, b).also { it.view = cameraView(it, pose) }
                        comps.removeAt(j)
                        merged = true
                        break@loop
                    }
                }
            }
        }
    }

    /** Moment-matched merge of two components in state space. */
    private fun mergePair(
        a: Component,
        b: Component,
    ): Component {
        val m = max(a.logW, b.logW)
        val wa = exp(a.logW - m)
        val wb = exp(b.logW - m)
        val w = wa + wb
        val bm =
            b.g.mean
                .copyOf()
                .also { it[3] = a.g.mean[3] + wrapAngle(it[3] - a.g.mean[3]) }
        val mean = DoubleArray(4) { (wa * a.g.mean[it] + wb * bm[it]) / w }
        val da = DoubleArray(4) { a.g.mean[it] - mean[it] }
        val db = DoubleArray(4) { bm[it] - mean[it] }
        val outer = { d: DoubleArray -> Mat(4, 4, DoubleArray(16) { d[it / 4] * d[it % 4] }) }
        val cov = ((a.g.cov + outer(da)) * (wa / w) + (b.g.cov + outer(db)) * (wb / w)).symmetrized()
        mean[3] = wrapAngle(mean[3])
        val keep = if (wa >= wb) a else b
        return Component(
            keep.id,
            Gauss4(mean, cov),
            m + ln(w),
            minOf(a.bornTs, b.bornTs),
            max(a.lastSupportTs, b.lastSupportTs),
            keep.source,
        )
    }

    private fun spawn(
        g: Gauss4,
        logW: Double,
        tNs: Long,
        source: HypothesisSource,
    ) {
        comps += Component(nextId++, g, logW, tNs, tNs, source).also { c -> lastPose?.let { c.view = cameraView(c, it) } }
    }

    /** Look-alike views of the view at ([place], [bin]) (docs/07 §3.3). */
    private fun lookAlikesOf(
        place: String,
        bin: Int,
    ): List<LookAlike> =
        map.lookAlikes(
            place,
            bin,
            cfg.mixture.lookalikeMinSimilarity,
            cfg.mixture.maxLookalikes,
            cfg.mixture.lookalikeExclusionM,
        )

    /**
     * The state under which the camera stands at the look-alike view [to]
     * instead of the view at ([from], [fromBin]): the camera position p maps
     * to R(d) (p - n) + n' and the yaw to yaw + d, where n and n' are the two
     * view nodes and d the turn between their heading bins. For the same view
     * on another floor this is the floor shift; for a half-turn twin it turns
     * the alignment half a turn about the floor centre.
     */
    private fun twinOf(
        g: Gauss4,
        from: String,
        fromBin: Int,
        to: LookAlike,
    ): Gauss4 {
        val delta = 2.0 * PI * (to.bin - fromBin) / map.headingBins
        val n = map.position(from)
        val n2 = map.position(to.node)
        val r = rotY(delta)
        val t = r * (Vec3(g.mean[0], g.mean[1], g.mean[2]) - n) + n2
        val c = cos(delta)
        val s = sin(delta)
        val j =
            Mat.of(
                doubleArrayOf(c, 0.0, s, 0.0),
                doubleArrayOf(0.0, 1.0, 0.0, 0.0),
                doubleArrayOf(-s, 0.0, c, 0.0),
                doubleArrayOf(0.0, 0.0, 0.0, 1.0),
            )
        val mean = doubleArrayOf(t.x, t.y, t.z, wrapAngle(g.mean[3] + delta))
        return Gauss4(mean, (j * g.cov * j.transpose()).symmetrized())
    }

    /**
     * Spawns a component from a fix together with its twins: the same camera
     * at every look-alike view, on other floors and on the same floor (docs/07
     * §3.3). A fix may itself be a confuser from a look-alike view, so its
     * twins start with the weight of that explanation, (1 - p) a / K relative
     * to p for K twins, scaled by how aliased the view is. Without twins, a
     * lone confuser would make a one-component belief that is certain by
     * normalisation alone.
     */
    private fun spawnWithTwins(
        m: FixMeasurement,
        logW: Double,
        tNs: Long,
    ) {
        // The belief before this answer: what a floor-moving newcomer is weighed against (D-0178).
        val ref = comps.maxByOrNull { it.logW }
        val g = Ekf4.fromMeasurement(m)
        spawn(g, logW + floorHistoryShift(g, ref), tNs, HypothesisSource.SERVER)
        val c = comps.last()
        val view = c.view ?: return
        val place = view.place ?: return
        val bin = headingBin(view.heading, map.headingBins)
        val twins = lookAlikesOf(place, bin)
        if (twins.isEmpty()) return
        val alias = map.signature(place, bin)?.aliasScore ?: 1.0
        val p = m.pCorrect.coerceIn(P_EPS, 1.0 - P_EPS)
        val share = cfg.mixture.aliasConfuserShare
        val twinLog = logW + ln((1.0 - p) * share * alias.coerceIn(P_EPS, 1.0) / (twins.size * p))
        for (l in twins) {
            val tg = twinOf(g, place, bin, l)
            spawn(tg, twinLog + floorHistoryShift(tg, ref), tNs, HypothesisSource.SERVER)
        }
    }

    /**
     * How much the floor history of the tracking stretch favours [g] over the
     * reference component [ref] (D-0178), in log weight; zero without a
     * reference or with the history off. Hypotheses that put the camera on
     * the same floors as [ref] at every past answer differ by nothing; one a
     * storey away pays for every answer that put the camera where [ref] does.
     */
    private fun floorHistoryShift(
        g: Gauss4,
        ref: Component?,
    ): Double {
        if (ref == null || !cfg.mixture.floorHistory || history.isEmpty()) return 0.0
        val anc = anchor ?: return 0.0
        return cfg.fusion.betaVisual * (floorHistoryLogLik(g.mean[1], anc) - floorHistoryLogLik(ref.g.mean[1], anc))
    }

    /**
     * Log-likelihood of the stretch's answers for an alignment whose vertical
     * offset at the anchor is [offsetY]: per answer, the odds of the best
     * hypothesis on the floor this alignment puts its camera on, else a missed
     * detection, and the confuser rate for every other hypothesis.
     */
    private fun floorHistoryLogLik(
        offsetY: Double,
        anc: Anchor,
    ): Double {
        val mix = cfg.mixture
        var ll = 0.0
        for (a in history) {
            val floor = map.floorAtHeight(a.cameraY - anc.origin.y + offsetY)
            var own = 0.0
            for ((f, p) in a.floors) {
                if (f != floor) continue
                val pp = p.coerceIn(P_EPS, 1.0 - P_EPS)
                own = max(own, (pp / (1.0 - pp)) * ((1.0 - a.prior) / a.prior))
            }
            val others = a.floors.size - if (own > 0.0) 1 else 0
            ll += (if (own > 0.0) ln(mix.defaultPDetect * own) else ln(1.0 - mix.defaultPDetect)) + others * ln(mix.aliasConfuserShare)
        }
        return ll
    }

    /** The answer's hypotheses enter the floor history, judged by height as the belief judges floors. */
    private fun remember(
        tNs: Long,
        pose: Se3,
        ms: List<FixMeasurement>,
        prior: Double,
    ) {
        if (!cfg.mixture.floorHistory) return
        history.addLast(PastAnswer(tNs, pose.translation.y, ms.map { (map.floorAtHeight(it.z[1]) ?: it.floor) to it.pCorrect }, prior))
        val oldest = tNs - secondsToNs(cfg.mixture.floorHistoryS)
        while (history.isNotEmpty() && history.first().tNs < oldest) history.removeFirst()
    }

    /** [g] moved by whole storeys onto every other floor: where a stacked look-alike's answer lands (D-0178). */
    private fun stackedOf(
        g: Gauss4,
        floor: Int,
    ): List<Gauss4> {
        if (!cfg.mixture.floorHistory) return emptyList()
        val y = map.floorY[floor] ?: return emptyList()
        return map.floors.filter { it != floor }.map { f ->
            Gauss4(g.mean.copyOf().also { it[1] += map.floorY.getValue(f) - y }, g.cov)
        }
    }

    private fun refreshViews() {
        val pose = lastPose ?: return
        for (c in comps) c.view = cameraView(c, pose)
    }

    // Motion and tracking

    private fun onArPose(e: ArPose) {
        if (e.tracking != TrackingState.TRACKING) return
        val pose = Se3.fromRowMajor(e.arFromCamGl.toDoubleArray())
        val anc = anchor ?: Anchor(pose.translation).also { anchor = it }
        poses.addLast(e.tNs to pose)
        while (poses.isNotEmpty() && e.tNs - poses.first().first > POSE_BUFFER_NS) poses.removeFirst()
        val prev = lastPose
        if (prev != null) {
            val d = pose.translation - prev.translation
            val horiz = hypot(d.x, d.z)
            val dist = d.norm()
            val stairs = abs(d.y) > cfg.motion.stairsMinSlope * horiz
            if (dist > 0.0) for (c in comps) c.g = Ekf4.predict(c.g, dist, stairs, cfg.filter)
        }
        lastPose = pose
        val rel = anc.toAnchor(pose.translation)
        if (rel.norm() > cfg.filter.reanchorDistanceM) {
            for (c in comps) c.g = Ekf4.reanchor(c.g, rel)
            anchor = Anchor(pose.translation)
        }
        pendingLift?.let {
            pendingLift = null
            reinitAfterLift(it, e.tNs)
        }
        refreshViews()
        val mapDue = lastMapCheckNs.let { it == null || e.tNs - it >= secondsToNs(cfg.motion.mapCheckPeriodS) }
        if (comps.isNotEmpty() && mapDue) {
            lastMapCheckNs = e.tNs
            mapMatch()
        }
    }

    private fun onTracking(e: TrackingChange) {
        if (e.state != TrackingState.TRACKING) {
            if (tracking == TrackingState.TRACKING) {
                floorsBeforeLift = floorPosterior()
                floorsBeforeLiftNs = e.tNs
            }
            if (lostSinceNs == null) lostSinceNs = e.tNs
            tracking = e.state
            lastPose = null
            return
        }
        if (tracking != TrackingState.TRACKING) {
            tracking = TrackingState.TRACKING
            for (c in comps) c.g = Ekf4.inflateForReset(c.g, cfg.filter)
            // A long break ends the stretch whose alignment is one (D-0178); a
            // short one, as on a stairwell landing, keeps ARCore's world (E-11-01).
            val lost = lostSinceNs
            if (lost != null && e.tNs - lost >= secondsToNs(cfg.motion.shortLossS)) history.clear()
        }
        lostSinceNs = null
    }

    /** Map matching (docs/07 §3.4c): penalise cameras outside walkable space. */
    private fun mapMatch() {
        val tol = cfg.motion.offmapToleranceM
        val sigma = cfg.motion.mapSigmaM
        for (c in comps) {
            val v = c.view ?: continue
            val d = map.outsideDistance(v.eye, v.floor)
            if (d > tol) c.logW += cfg.fusion.betaMap * (-0.5 * ((d - tol) / sigma) * ((d - tol) / sigma))
        }
        tidy()
    }

    private fun onMotion(e: MotionEvent) {
        when (e.kind) {
            MotionKind.LIFT -> {
                pendingLift = e
            }

            MotionKind.STAIRS -> {
                if (comps.isEmpty()) return
                refreshViews()
                val ll = cfg.fusion.betaMotion * ln(cfg.motion.stairsMismatchFactor)
                for (c in comps) {
                    val v = c.view ?: continue
                    val near =
                        map.stairsNodes[v.floor].orEmpty().any {
                            hypot(it.xyz[0] - v.eye.x, it.xyz[2] - v.eye.z) <= cfg.motion.stairsNodeRadiusM
                        }
                    if (!near) c.logW += ll
                }
                tidy()
            }
        }
    }

    /**
     * After a lift ride (docs/07 §3.4c): one component per landing of the
     * ridden lift, facing out, weighted by the measured height change.
     */
    private fun reinitAfterLift(
        e: MotionEvent,
        tNs: Long,
    ) {
        val pose = lastPose ?: return
        val anc = anchor ?: return
        val before = floorsAtRideStart(e).ifEmpty { comps.mapNotNull { it.view?.floor }.associateWith { 1.0 } }
        val landings = rideLandings(e)
        floorsBeforeLift = emptyMap()
        floorsBeforeLiftNs = null
        history.clear()
        val sd = cfg.motion.liftDySdM
        val pA = anc.toAnchor(pose.translation)
        val viewA = viewHeading(pose.rotation)
        val posSd = cfg.motion.liftReinitPosSdM
        val ySd = cfg.motion.liftReinitHeightSdM
        val yawSd = Math.toRadians(cfg.motion.liftReinitYawSdDeg)
        val cov = Mat.diag(doubleArrayOf(posSd * posSd, ySd * ySd, posSd * posSd, yawSd * yawSd))
        comps.clear()
        for (lift in landings) {
            val g = lift.floor
            val prior =
                if (before.isEmpty()) {
                    1.0
                } else {
                    before.entries.sumOf { (f, w) ->
                        val expected = map.floorY.getValue(g) - (map.floorY[f] ?: map.floorY.getValue(g))
                        w * exp(-0.5 * ((e.dyM - expected) / sd) * ((e.dyM - expected) / sd))
                    }
                }
            val heading = liftExitHeading(lift.door) ?: continue
            val yaw = wrapAngle(heading - viewA)
            val eye = lift.position + Vec3(0.0, cfg.motion.liftEyeHeightM, 0.0)
            val t = eye - rotY(yaw) * pA
            spawn(Gauss4(doubleArrayOf(t.x, t.y, t.z, yaw), cov), ln(max(prior, MIN_PRIOR)), tNs, HypothesisSource.LIFT_REINIT)
        }
        tidy()
    }

    /**
     * Where the person can leave the lift (D-0076, D-0195): the landings of
     * the shaft whose door was nearest the camera before the ride [e] under
     * the most likely hypothesis, within `lift_door_radius_m`; the landings of
     * every lift door when that is unknown.
     */
    private fun rideLandings(e: MotionEvent): List<LiftLanding> {
        val stack = cfg.motion.liftStackRadiusM
        val reach = cfg.motion.liftLandingRadiusM
        val all =
            map.liftDoors.values
                .flatten()
                .flatMap { map.liftLandings(it.id, stack, reach) }
        val pose = poses.lastOrNull { it.first <= e.startTNs }?.second ?: return all
        val best = comps.maxByOrNull { it.logW } ?: return all
        val v = cameraView(best, pose)
        val door =
            map.liftDoors[v.floor]
                .orEmpty()
                .minByOrNull { hypot(it.xyz[0] - v.eye.x, it.xyz[2] - v.eye.z) }
                ?.takeIf { hypot(it.xyz[0] - v.eye.x, it.xyz[2] - v.eye.z) <= cfg.motion.liftDoorRadiusM }
                ?: return all
        return map.liftLandings(door.id, stack, reach)
    }

    /**
     * The floor posterior just before the ride [e]: the snapshot taken when
     * tracking was lost, if no tracked pose came between it and the start of
     * the ride; otherwise (a ride ARCore tracked through, after an older
     * tracking loss) the components seen from the last pose before the ride.
     */
    private fun floorsAtRideStart(e: MotionEvent): Map<Int, Double> {
        val lastBefore = poses.lastOrNull { it.first <= e.startTNs }
        val snapNs = floorsBeforeLiftNs
        if (snapNs != null && (lastBefore == null || snapNs >= lastBefore.first)) return floorsBeforeLift
        val pose = lastBefore?.second ?: return emptyMap()
        val w = weights()
        val out = HashMap<Int, Double>()
        comps.forEachIndexed { i, c ->
            val f = cameraView(c, pose).floor
            out[f] = (out[f] ?: 0.0) + w[i]
        }
        return out
    }

    /** Heading from a lift door toward the corridor it opens onto. */
    private fun liftExitHeading(liftId: String): Double? {
        val lift = map.nodes.getValue(liftId)
        val edge =
            map.nav.edges.firstOrNull {
                it.kind == EdgeKind.WALK && (it.u == liftId || it.v == liftId)
            } ?: return null
        val other = map.nodes.getValue(if (edge.u == liftId) edge.v else edge.u)
        return atan2(-(other.xyz[0] - lift.xyz[0]), -(other.xyz[2] - lift.xyz[2]))
    }

    private fun onUser(e: UserAction) {
        if (e.action != UserActionKind.FLOOR_ANSWER || comps.isEmpty()) return
        val answer = e.value?.toIntOrNull() ?: return
        val r = map.calibration.floorAnswerReliability ?: return
        val n = map.floors.size
        if (n < 2) return
        for (c in comps) {
            val floor = c.view?.floor ?: continue
            c.logW += cfg.fusion.betaAnswer * ln(if (floor == answer) r else (1.0 - r) / (n - 1))
        }
        tidy()
    }

    // Server fixes

    private fun onFix(e: LocalizeResult) {
        // Every request ends here, answered or not, so its pose leaves the table either way.
        val pose = pending.remove(e.requestId) ?: return
        val response = e.response ?: return
        val anc = anchor ?: return
        val ms =
            response.hypotheses
                .map { FixMeasurement.from(it, pose, anc, cfg.filter) }
                .filter { it.tilt <= gravityGate }
        // The base rate of the calibrator that produced these p_correct
        // values (D-0158); the config default only for uncalibrated answers.
        val prior = response.calibrator?.priorCorrect ?: cfg.mixture.fixPriorCorrect
        if (comps.isEmpty()) {
            for (m in ms.filter { it.pCorrect >= cfg.mixture.initMinPCorrect }) {
                spawnWithTwins(m, ln(m.pCorrect), e.tNs)
            }
            if (comps.isNotEmpty()) lastSupportNs = e.tNs
            tidy()
        } else {
            updateWithFixes(ms, pose, e.tNs, prior)
        }
        remember(e.tNs, pose, ms, prior)
    }

    /**
     * The aliasing-aware weight update (docs/07 §3.3). Under component j each
     * fix is, by gating, its own fix (at j's pose), an alias (at one of j's
     * look-alike twins) or unexplained, with likelihood
     * p_D(j) * odds(p_correct), the confuser rate per twin, or a small
     * constant; a missing own fix costs (1 - p_D(j)). Gating uses the
     * component covariance plus the confuser spread; the strict Mahalanobis
     * gate only decides which fix updates the component's state.
     */
    private fun updateWithFixes(
        ms: List<FixMeasurement>,
        pose: Se3,
        tNs: Long,
        prior: Double,
    ) {
        val mix = cfg.mixture
        val gatedAny = BooleanArray(ms.size)
        val bestFor = arrayOfNulls<Ekf4.Update>(comps.size)
        val logLik = DoubleArray(comps.size)
        for ((j, c) in comps.withIndex()) {
            val view = cameraView(c, pose)
            val bin = headingBin(view.heading, map.headingBins)
            val sig = view.place?.let { map.signature(it, bin) }
            val pD = if (mix.useNegativeEvidence) sig?.localizability ?: mix.defaultPDetect else mix.defaultPDetect
            val twins = view.place?.let { place -> lookAlikesOf(place, bin).map { twinOf(c.g, place, bin, it) } } ?: emptyList()
            val stacked = stackedOf(c.g, view.floor)
            val confuser = mix.aliasConfuserShare / max(1, twins.size)
            var ownBest = -1
            var ownOdds = 0.0
            val kind = IntArray(ms.size) { UNEXPLAINED }
            var bestLik = Double.NEGATIVE_INFINITY
            for ((i, m) in ms.withIndex()) {
                val u = Ekf4.evaluate(c.g, m)
                if (u.d2 < gateD2) {
                    gatedAny[i] = true
                    if (u.logLikelihood > bestLik) {
                        bestLik = u.logLikelihood
                        bestFor[j] = u
                    }
                }
                val soft = (u.s + aliasSpread).inverse()
                if (mahalanobis(u.innovation, soft) < gateD2) {
                    // Own-gated: the best of these is the own fix; any other
                    // counts as a same-floor confuser.
                    kind[i] = ALIAS
                    val p = m.pCorrect.coerceIn(P_EPS, 1.0 - P_EPS)
                    val odds = (p / (1.0 - p)) * ((1.0 - prior) / prior)
                    if (odds > ownOdds) {
                        ownOdds = odds
                        ownBest = i
                    }
                    continue
                }
                for (tw in twins + stacked) {
                    val ut = Ekf4.evaluate(tw, m)
                    if (mahalanobis(ut.innovation, (ut.s + aliasSpread).inverse()) < gateD2) {
                        kind[i] = ALIAS
                        break
                    }
                }
            }
            var ll = 0.0
            for (i in ms.indices) {
                ll +=
                    when {
                        i == ownBest -> ln(pD * ownOdds)
                        kind[i] == ALIAS -> ln(confuser)
                        else -> ln(mix.unexplainedFixLikelihood)
                    }
            }
            if (ownBest < 0) ll += ln(1.0 - pD)
            logLik[j] = ll
        }
        for ((j, c) in comps.withIndex()) {
            c.logW += cfg.fusion.betaVisual * logLik[j]
            bestFor[j]?.let {
                c.g = it.posterior
                c.lastSupportTs = tNs
                lastSupportNs = tNs
            }
        }
        normalize()
        for ((i, m) in ms.withIndex()) {
            if (!gatedAny[i] && m.pCorrect >= mix.spawnMinPCorrect) {
                spawnWithTwins(m, ln(m.pCorrect * mix.spawnWeight), tNs)
            }
        }
        refreshViews()
        tidy()
    }

    private fun mahalanobis(
        nu: DoubleArray,
        sInv: Mat,
    ): Double {
        val q = sInv * nu
        return nu.indices.sumOf { nu[it] * q[it] }
    }

    // Text and Wi-Fi

    private fun poseAt(tNs: Long): Se3? {
        val tol = (cfg.filter.poseMatchToleranceMs * MS_TO_NS).toLong()
        return poses.minByOrNull { abs(it.first - tNs) }?.takeIf { abs(it.first - tNs) <= tol }?.second
    }

    /** Anchors whose text best matches [text], or null when nothing is close enough. */
    fun bestMatches(text: String): Set<String>? {
        val c = TextMatch.canonical(text)
        if (c.isEmpty()) return null
        var best = -1.0
        val out = HashSet<String>()
        for ((key, anchors) in map.anchorsByText) {
            val s = TextMatch.similarity(c, key)
            if (s > best + SIM_EPS) {
                best = s
                out.clear()
            }
            if (abs(s - best) <= SIM_EPS) anchors.forEach { out += it.id }
        }
        return out.takeIf { best >= cfg.text.minSimilarity }
    }

    private fun onOcr(e: OcrResult) {
        if (comps.isEmpty()) return
        val pose = poseAt(e.frameTNs) ?: return
        val matches = e.strings.mapNotNull { bestMatches(it.text) }.filter { confirmed(it, e.tNs) }
        if (matches.isEmpty()) return
        val epsRead = map.calibration.ocrEpsRead
        val epsMis = map.calibration.ocrEpsMis
        val scale = if (e.highRes) 1.0 else cfg.text.routineRangeScale
        for (c in comps) {
            val v = cameraView(c, pose)
            val visible = map.visibleAnchors(v.eye, v.heading, v.floor, scale, halfFov, maxFacing).map { it.id }.toSet()
            var ll = 0.0
            for (m in matches) ll += ln(if (m.any { it in visible }) 1.0 - epsRead else epsMis)
            c.logW += cfg.fusion.betaText * ll
        }
        tidy()
    }

    /**
     * Whether the read of plates [anchors] counts now (S11.9, D-0191). Plates
     * on every floor say nothing about the floor and always count. A read that
     * rules out a floor counts once `confirm_reads` reads of the same plates
     * came within `confirm_window_s`, so a single floor-digit misread never
     * moves the floor, and later reads of the same plate in that window are the
     * same evidence again and do not count.
     */
    private fun confirmed(
        anchors: Set<String>,
        tNs: Long,
    ): Boolean {
        val floors = anchors.mapNotNullTo(HashSet()) { map.anchorsById[it]?.floor }
        if (floors.containsAll(map.floors) || cfg.text.confirmReads <= 1) return true
        val window = secondsToNs(cfg.text.confirmWindowS)
        plateReads.values.removeIf { tNs - it.lastNs > window }
        val r = plateReads.getOrPut(anchors) { PlateReads(0, tNs, false) }
        r.count++
        r.lastNs = tNs
        if (r.applied || r.count < cfg.text.confirmReads) return false
        r.applied = true
        return true
    }

    private fun onWifi(e: WifiScan) {
        if (comps.isEmpty() || map.wifi == null || e.observations.isEmpty()) return
        val tau = map.calibration.wifiTauDb ?: return
        val missing = cfg.wifi.missingRssiDbm
        val obs = e.observations.associate { it.bssidHash to it.rssi }
        refreshViews()
        for (c in comps) {
            val v = c.view ?: continue
            val fp = v.place?.let { map.fingerprint(it) } ?: continue
            val mean = fp.aps.associate { it.bssidHash to it.meanRssi }
            val union = obs.keys + mean.keys
            val common = obs.keys.count { it in mean }
            val d2 = union.sumOf { b -> ((obs[b] ?: missing) - (mean[b] ?: missing)).let { it * it } } / max(1, common)
            c.logW += cfg.fusion.betaWifi * (-d2 / (2.0 * tau * tau))
        }
        tidy()
    }

    // Output

    /** The belief as the contract reports it, with alignments in the AR frame. */
    fun summary(tNs: Long = nowNs): BeliefSummary {
        val w = weights()
        val anc = anchor
        val committed = committed()
        val hyps =
            comps.mapIndexed { i, c ->
                val full = if (anc != null) Ekf4.reanchor(c.g, -anc.origin) else c.g
                val m = full.mean
                Hypothesis(
                    id = c.id,
                    comp = Gaussian4(Pose4Msg(m[0], m[1], m[2], m[3]), full.cov.toRowMajor().toList()),
                    weight = w[i],
                    floor = c.view?.floor ?: map.floors.first(),
                    placeNode = c.view?.place ?: "",
                    bornTs = c.bornTs,
                    lastSupportTs = c.lastSupportTs,
                    source = c.source,
                )
            }
        val since = lastSupportNs?.let { (tNs - it) / NS_PER_S } ?: Double.POSITIVE_INFINITY
        val flag =
            when {
                comps.isEmpty() -> IntegrityFlag.LOST
                committed != null -> IntegrityFlag.OK
                since > cfg.commit.lostAfterS -> IntegrityFlag.LOST
                since > cfg.commit.degradedAfterS -> IntegrityFlag.DEGRADED
                else -> IntegrityFlag.AMBIGUOUS
            }
        val pose = lastPose
        val shown = committed ?: comps.withIndex().maxByOrNull { w[it.index] }?.value
        val pl = if (shown != null && pose != null && anc != null) horizontalErrorM(shown, pose, anc) else null
        return BeliefSummary(
            hypotheses = hyps,
            entropyBits = entropyBits(),
            committed = committed != null,
            committedId = committed?.id,
            integrityFlag = flag,
            horizontalErrorM = pl,
        )
    }

    /** The current AR camera pose and yaw, for other modules. */
    fun cameraYawA(): Double? = lastPose?.let { yawOf(it.rotation) }

    private fun secondsToNs(s: Double): Long = (s * NS_PER_S).toLong()

    private companion object {
        const val LN2 = 0.6931471805599453
        const val NS_PER_S = 1e9
        const val MS_TO_NS = 1e6
        const val POSE_BUFFER_NS = 60_000_000_000L
        const val UNEXPLAINED = 0
        const val ALIAS = 1
        const val P_EPS = 1e-6
        const val SIM_EPS = 1e-12
        const val MIN_PRIOR = 1e-12
    }
}
