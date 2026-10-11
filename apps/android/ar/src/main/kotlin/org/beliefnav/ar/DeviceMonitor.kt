package org.beliefnav.ar

import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.BatteryManager
import android.os.Debug
import android.os.PowerManager
import android.os.SystemClock
import org.beliefnav.contracts.capture.DeviceSample

/**
 * Heat, battery and memory of the phone (tests T1 and T10, docs/17 6).
 * A sample costs a few milliseconds (PSS), so take it off the GL thread.
 */
class DeviceMonitor(
    context: Context,
    private val forecastS: Int,
) {
    private val app = context.applicationContext
    private val power = app.getSystemService(PowerManager::class.java)

    fun sample(): DeviceSample {
        // The battery broadcast is sticky: registering with no receiver reads the latest one.
        val battery = app.registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED))
        val scale = battery?.getIntExtra(BatteryManager.EXTRA_SCALE, PERCENT) ?: PERCENT
        val level = battery?.getIntExtra(BatteryManager.EXTRA_LEVEL, 0) ?: 0
        val headroom = power?.getThermalHeadroom(forecastS)?.toDouble()?.takeUnless { it.isNaN() }
        return DeviceSample(
            tBootNs = SystemClock.elapsedRealtimeNanos(),
            thermalStatus = power?.currentThermalStatus ?: UNKNOWN,
            headroom = headroom,
            batteryTempC = (battery?.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, 0) ?: 0) / TENTHS,
            batteryPct = if (scale > 0) level * PERCENT / scale else 0,
            charging = (battery?.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0) ?: 0) != 0,
            appPssMb = Debug.getPss() / KB_PER_MB,
        )
    }

    private companion object {
        const val PERCENT = 100
        const val TENTHS = 10.0
        const val KB_PER_MB = 1024.0
        const val UNKNOWN = -1
    }
}
