package com.bigoke.oldy

import android.content.Context
import android.os.Build
import android.os.SystemClock
import android.os.VibrationEffect
import android.os.Vibrator
import android.os.VibratorManager

/**
 * Mechanical-feeling haptics. Uses rich composition primitives where the motor supports them
 * (OnePlus / Pixel class linear motors) and falls back to short one-shots elsewhere.
 */
class Haptics(context: Context) {
    private val vibrator: Vibrator = if (Build.VERSION.SDK_INT >= 31) {
        (context.getSystemService(Context.VIBRATOR_MANAGER_SERVICE) as VibratorManager).defaultVibrator
    } else {
        @Suppress("DEPRECATION")
        context.getSystemService(Context.VIBRATOR_SERVICE) as Vibrator
    }
    @Volatile var enabled = true
    private var lastTick = 0L

    private val hasPrimitives: Boolean = Build.VERSION.SDK_INT >= 30 && runCatching {
        vibrator.areAllPrimitivesSupported(
            VibrationEffect.Composition.PRIMITIVE_TICK,
            VibrationEffect.Composition.PRIMITIVE_LOW_TICK,
            VibrationEffect.Composition.PRIMITIVE_CLICK
        )
    }.getOrDefault(false)

    private val hasThud: Boolean = Build.VERSION.SDK_INT >= 31 && runCatching {
        vibrator.areAllPrimitivesSupported(VibrationEffect.Composition.PRIMITIVE_THUD)
    }.getOrDefault(false)

    private fun primitive(p: Int, scale: Float) {
        if (Build.VERSION.SDK_INT >= 30) {
            vibrator.vibrate(VibrationEffect.startComposition().addPrimitive(p, scale.coerceIn(0f, 1f)).compose())
        }
    }

    private fun oneShot(ms: Long, amp: Int) {
        if (vibrator.hasAmplitudeControl()) vibrator.vibrate(VibrationEffect.createOneShot(ms, amp.coerceIn(1, 255)))
        else vibrator.vibrate(VibrationEffect.createOneShot(ms, VibrationEffect.DEFAULT_AMPLITUDE))
    }

    /** Fine detent while turning a knob. [strength] 0..1 */
    fun tick(strength: Float = 0.5f) {
        if (!enabled) return
        val now = SystemClock.uptimeMillis()
        if (now - lastTick < 14) return
        lastTick = now
        if (hasPrimitives) primitive(VibrationEffect.Composition.PRIMITIVE_LOW_TICK, 0.25f + 0.75f * strength)
        else oneShot(4, (40 + 120 * strength).toInt())
    }

    /** A firmer detent – landing on a station, a selector position. */
    fun click(strength: Float = 0.8f) {
        if (!enabled) return
        lastTick = SystemClock.uptimeMillis()
        if (hasPrimitives) primitive(VibrationEffect.Composition.PRIMITIVE_CLICK, strength)
        else if (Build.VERSION.SDK_INT >= 29) vibrator.vibrate(VibrationEffect.createPredefined(VibrationEffect.EFFECT_CLICK))
        else oneShot(10, (200 * strength).toInt())
    }

    /** Heavy mechanical snap – power switch, toggle switch, end stop. */
    fun thud(strength: Float = 1f) {
        if (!enabled) return
        lastTick = SystemClock.uptimeMillis()
        if (hasThud) primitive(VibrationEffect.Composition.PRIMITIVE_THUD, strength)
        else if (hasPrimitives) primitive(VibrationEffect.Composition.PRIMITIVE_CLICK, 1f)
        else if (Build.VERSION.SDK_INT >= 29) vibrator.vibrate(VibrationEffect.createPredefined(VibrationEffect.EFFECT_HEAVY_CLICK))
        else oneShot(18, 255)
    }
}
