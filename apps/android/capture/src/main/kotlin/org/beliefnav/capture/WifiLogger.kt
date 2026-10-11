package org.beliefnav.capture

import android.Manifest
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.net.wifi.ScanResult
import android.net.wifi.WifiManager
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import androidx.core.content.ContextCompat
import org.beliefnav.contracts.capture.WifiResult
import org.beliefnav.contracts.capture.WifiScan
import java.security.MessageDigest

/**
 * Wi-Fi scans as fast as the OS allows (docs/08 3): a new scan is requested
 * when the previous results arrive, at least [CaptureSettings.wifiMinGapMs]
 * apart. Needs the location permission; throttling must be off on the
 * scanning phone for dense fingerprints.
 */
class WifiLogger(
    context: Context,
    private val settings: CaptureSettings,
    private val sink: (WifiScan) -> Unit,
) {
    private val app = context.applicationContext
    private val wifi = app.getSystemService(WifiManager::class.java)
    private val handler = Handler(Looper.getMainLooper())
    private var running = false
    private var lastRequestMs = 0L

    // One pending request at a time: a refused scan and a results broadcast
    // may both try to schedule the next one.
    private val next = Runnable { request() }

    /** Whether Android throttles scans (Developer options, Wi-Fi scan throttling). */
    val throttled: Boolean get() = wifi?.isScanThrottleEnabled ?: true

    private val receiver =
        object : BroadcastReceiver() {
            override fun onReceive(
                c: Context,
                intent: Intent,
            ) {
                if (!running) return
                if (intent.getBooleanExtra(WifiManager.EXTRA_RESULTS_UPDATED, false)) {
                    val now = SystemClock.elapsedRealtimeNanos()
                    val results = results()
                    sink(WifiScan(now, results.map { it.toResult() }))
                }
                schedule((lastRequestMs + settings.wifiMinGapMs - SystemClock.elapsedRealtime()).coerceAtLeast(0))
            }
        }

    fun start() {
        running = true
        ContextCompat.registerReceiver(
            app,
            receiver,
            IntentFilter(WifiManager.SCAN_RESULTS_AVAILABLE_ACTION),
            ContextCompat.RECEIVER_NOT_EXPORTED,
        )
        request()
    }

    fun stop() {
        running = false
        handler.removeCallbacksAndMessages(null)
        runCatching { app.unregisterReceiver(receiver) }
    }

    private fun results(): List<ScanResult> {
        if (ContextCompat.checkSelfPermission(app, Manifest.permission.ACCESS_FINE_LOCATION) != PackageManager.PERMISSION_GRANTED) {
            return emptyList()
        }
        return try {
            wifi?.scanResults.orEmpty()
        } catch (_: SecurityException) {
            emptyList()
        }
    }

    private fun request() {
        if (!running) return
        lastRequestMs = SystemClock.elapsedRealtime()
        // Deprecated but the only way to ask for a scan; a refused request
        // still ends in a results broadcast, which schedules the next one.
        @Suppress("DEPRECATION")
        val started = runCatching { wifi?.startScan() ?: false }.getOrDefault(false)
        if (!started) schedule(settings.wifiMinGapMs)
    }

    private fun schedule(delayMs: Long) {
        handler.removeCallbacks(next)
        handler.postDelayed(next, delayMs)
    }

    private fun ScanResult.toResult(): WifiResult {
        val ssid =
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                wifiSsid?.bytes ?: ByteArray(0)
            } else {
                @Suppress("DEPRECATION")
                SSID.orEmpty().toByteArray()
            }
        return WifiResult(BSSID.orEmpty(), hash(ssid), level, frequency, timestamp * NS_PER_US)
    }

    private fun hash(ssid: ByteArray): String =
        MessageDigest
            .getInstance("SHA-256")
            .digest(ssid)
            .joinToString("") { "%02x".format(it) }
            .take(settings.ssidHashChars)

    private companion object {
        const val NS_PER_US = 1_000L
    }
}
