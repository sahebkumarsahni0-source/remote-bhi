package com.remotebhi.app.accessibility

import android.accessibilityservice.AccessibilityService
import android.accessibilityservice.GestureDescription
import android.content.Context
import android.graphics.Path
import android.os.Handler
import android.os.Looper
import android.util.DisplayMetrics
import android.view.WindowManager
import android.view.accessibility.AccessibilityEvent

/**
 * Consent-gated AccessibilityService for Remote Technical Support.
 * Only executes tap/swipe gestures when:
 * 1. The device owner manually enabled it in Android Settings -> Accessibility, AND
 * 2. An active Remote Bhi support session has explicit ACCESSIBILITY_ASSIST consent.
 */
class RemoteAssistAccessibilityService : AccessibilityService() {

    private val mainHandler = Handler(Looper.getMainLooper())

    companion object {
        @Volatile
        var instance: RemoteAssistAccessibilityService? = null

        @Volatile
        var sessionConsentGranted: Boolean = false
    }

    override fun onServiceConnected() {
        super.onServiceConnected()
        instance = this
    }

    override fun onAccessibilityEvent(event: AccessibilityEvent?) {
        // No background logging or monitoring of user events.
    }

    override fun onInterrupt() {
        sessionConsentGranted = false
    }

    override fun onDestroy() {
        super.onDestroy()
        sessionConsentGranted = false
        instance = null
    }

    private fun getScreenDimensions(): Pair<Int, Int> {
        val wm = getSystemService(Context.WINDOW_SERVICE) as WindowManager
        val metrics = DisplayMetrics()
        @Suppress("DEPRECATION")
        wm.defaultDisplay.getRealMetrics(metrics)
        return Pair(metrics.widthPixels.coerceAtLeast(1), metrics.heightPixels.coerceAtLeast(1))
    }

    fun performRemoteTap(normX: Float, normY: Float) {
        if (!sessionConsentGranted) return
        val (w, h) = getScreenDimensions()
        val x = (normX.coerceIn(0f, 1f) * w)
        val y = (normY.coerceIn(0f, 1f) * h)

        mainHandler.post {
            val path = Path().apply { moveTo(x, y) }
            val gesture = GestureDescription.Builder()
                .addStroke(GestureDescription.StrokeDescription(path, 0L, 35L))
                .build()
            dispatchGesture(gesture, null, null)
        }
    }

    fun performRemoteSwipe(x1: Float, y1: Float, x2: Float, y2: Float, durationMs: Long = 180L) {
        if (!sessionConsentGranted) return
        val (w, h) = getScreenDimensions()
        val sx = x1.coerceIn(0f, 1f) * w
        val sy = y1.coerceIn(0f, 1f) * h
        val ex = x2.coerceIn(0f, 1f) * w
        val ey = y2.coerceIn(0f, 1f) * h

        mainHandler.post {
            val path = Path().apply {
                moveTo(sx, sy)
                lineTo(ex, ey)
            }
            val gesture = GestureDescription.Builder()
                .addStroke(GestureDescription.StrokeDescription(path, 0L, durationMs.coerceIn(100L, 1000L)))
                .build()
            dispatchGesture(gesture, null, null)
        }
    }
}
