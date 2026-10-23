package org.beliefnav.net

import org.beliefnav.contracts.config.QueryConfig

/**
 * The one query kept while the server is unreachable (docs/06 §9): only the
 * newest is worth sending, and only while its ARCore pose is fresh enough to
 * pair with an answer ([QueryConfig.queuedMaxAgeS]; [frameTNs] on the ARCore
 * clock).
 */
class OfflineQueue<Q>(
    private val cfg: QueryConfig = QueryConfig(),
) {
    private var held: Pair<Long, Q>? = null

    @Synchronized
    fun offer(
        frameTNs: Long,
        query: Q,
    ) {
        val h = held
        if (h == null || frameTNs >= h.first) held = frameTNs to query
    }

    /** The held query if it is still fresh at [nowNs]; it leaves the queue either way. */
    @Synchronized
    fun take(nowNs: Long): Q? {
        val h = held ?: return null
        held = null
        return if ((nowNs - h.first) / 1e9 <= cfg.queuedMaxAgeS) h.second else null
    }

    @Synchronized
    fun isEmpty(): Boolean = held == null
}
