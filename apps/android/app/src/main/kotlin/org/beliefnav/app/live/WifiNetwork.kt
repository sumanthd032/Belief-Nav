package org.beliefnav.app.live

import android.content.Context
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.net.NetworkRequest
import org.beliefnav.net.WifiRoute
import java.util.concurrent.TimeUnit
import java.util.concurrent.locks.ReentrantLock
import javax.net.SocketFactory
import kotlin.concurrent.withLock

/**
 * The phone's Wi-Fi network for the server calls (D-0225). On a weak signal,
 * Samsung's "Switch to mobile data" moves the default network to mobile data,
 * which cannot reach the campus server (D-0081). Holding a request for Wi-Fi
 * keeps Android from closing it while the app runs, and sockets opened on it
 * ([org.beliefnav.net.WifiSocketFactory]) reach the server whichever network
 * is the default.
 */
class WifiNetwork(
    context: Context,
) : WifiRoute {
    private val lock = ReentrantLock()
    private val changed = lock.newCondition()
    private var network: Network? = null

    init {
        val request = NetworkRequest.Builder().addTransportType(NetworkCapabilities.TRANSPORT_WIFI).build()
        context.getSystemService(ConnectivityManager::class.java).requestNetwork(
            request,
            object : ConnectivityManager.NetworkCallback() {
                override fun onAvailable(n: Network) {
                    lock.withLock {
                        network = n
                        changed.signalAll()
                    }
                }

                override fun onLost(n: Network) {
                    lock.withLock { if (network == n) network = null }
                }
            },
        )
    }

    override fun sockets(): SocketFactory? = lock.withLock { network?.socketFactory }

    override fun await(timeoutMs: Long): Boolean =
        lock.withLock {
            var leftNs = TimeUnit.MILLISECONDS.toNanos(timeoutMs)
            while (network == null) {
                if (leftNs <= 0) return false
                leftNs = changed.awaitNanos(leftNs)
            }
            true
        }
}
