package com.bigoke.oldy

import android.graphics.Bitmap
import android.graphics.ColorMatrix
import android.graphics.ColorMatrixColorFilter
import android.graphics.Paint
import android.graphics.PorterDuff
import android.graphics.PorterDuffXfermode
import android.graphics.RectF
import android.graphics.Typeface
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.TransformOrigin
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.drawIntoCanvas
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.nativeCanvas
import androidx.compose.ui.input.pointer.PointerInputChange
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.IntSize
import androidx.core.content.res.ResourcesCompat
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.atan2
import kotlin.math.floor
import kotlin.math.hypot
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

/** Maps canvas units (2800 x 1284 render frame) onto the screen. */
class Xf(val s: Float, val ox: Float, val oy: Float) {
    fun x(u: Float) = ox + u * s
    fun y(v: Float) = oy + v * s
    fun rect(r: RectF, dx: Float = 0f, dy: Float = 0f) = RectF(x(r.left + dx), y(r.top + dy), x(r.right + dx), y(r.bottom + dy))
    fun u(px: Float) = (px - ox) / s
    fun v(py: Float) = (py - oy) / s
}

private const val MHZ_PER_DEG = 20f / (3f * 360f)    // three full turns sweep the band

private fun wrapDeg(d: Float): Float { var a = d; while (a > 180f) a -= 360f; while (a < -180f) a += 360f; return a }

/** Which pre-rendered knurl frame shows a knob turned clockwise by [angle] degrees. */
private fun knobFrame(angle: Float, pitch: Float, frames: Int): Int {
    val p = ((angle % pitch) + pitch) % pitch
    val ccw = (pitch - p) % pitch
    return ((ccw / pitch * frames).roundToInt()) % frames
}

/** Per-backdrop colour grade so the radio sits in the light of the scene. (r, g, b, brightness) */
private val GRADES = listOf(
    floatArrayOf(1.00f, 1.00f, 1.00f, 1.00f),  // studio
    floatArrayOf(1.03f, 1.00f, 0.96f, 1.02f),  // morning
    floatArrayOf(1.10f, 0.93f, 0.80f, 0.92f),  // sunset
    floatArrayOf(1.00f, 0.86f, 0.74f, 0.58f),  // night (warm lantern)
    floatArrayOf(1.07f, 0.98f, 0.86f, 0.98f),  // bushveld
    floatArrayOf(1.00f, 1.01f, 1.02f, 1.04f),  // beach
    floatArrayOf(1.04f, 0.92f, 0.80f, 0.80f),  // lounge
    floatArrayOf(1.00f, 1.00f, 1.00f, 1.00f),  // photo
)

private fun gradeFilter(i: Int): ColorMatrixColorFilter {
    val g = GRADES[i]
    return ColorMatrixColorFilter(ColorMatrix().apply { setScale(g[0] * g[3], g[1] * g[3], g[2] * g[3], 1f) })
}

private enum class Drag { NONE, TUNE, VOL, BADGE, SELECTOR, FADER, TAP_BACK, TOGGLE }

@Composable
fun OldyScreen(gfx: Gfx, photoVersion: Int, onPickPhoto: () -> Unit) {
    val ctx = LocalContext.current
    val e = RadioEngine
    val L = gfx.layout
    val scope = rememberCoroutineScope()

    var screen by remember { mutableStateOf(IntSize(1, 1)) }
    var loaded by remember { mutableStateOf(false) }
    var backLoaded by remember { mutableStateOf(false) }
    var sceneBmp by remember { mutableStateOf<Bitmap?>(null) }
    val appear = remember { Animatable(0f) }
    val flip = remember { Animatable(0f) }          // 0 = front, 180 = back
    val selAngle = remember { L.selectors.keys.associateWith { Animatable(0f) } }
    var flipped by remember { mutableStateOf(false) }
    // camera: 0 = whole radio, 1 = close on tuning knob + dial, 2 = close on volume, 3 = service panel
    val camK = remember { Animatable(0f) }
    var camMode by remember { mutableIntStateOf(0) }
    val camJob = remember { arrayOfNulls<Job>(1) }

    val typeface = remember { ResourcesCompat.getFont(ctx, R.font.antonio) ?: Typeface.DEFAULT }
    val paint = remember { Paint(Paint.FILTER_BITMAP_FLAG or Paint.ANTI_ALIAS_FLAG) }
    val plain = remember { Paint(Paint.FILTER_BITMAP_FLAG or Paint.ANTI_ALIAS_FLAG) }
    val addPaint = remember { Paint(Paint.FILTER_BITMAP_FLAG).apply { xfermode = PorterDuffXfermode(PorterDuff.Mode.ADD) } }
    val ink = remember {
        Paint(Paint.ANTI_ALIAS_FLAG).apply {
            this.typeface = typeface; color = android.graphics.Color.rgb(36, 36, 38)
            xfermode = PorterDuffXfermode(PorterDuff.Mode.MULTIPLY); textAlign = Paint.Align.CENTER
            fontVariationSettings = "'wght' 380"
        }
    }
    val pencil = remember { Paint(Paint.ANTI_ALIAS_FLAG).apply { color = android.graphics.Color.argb(150, 70, 70, 78); strokeCap = Paint.Cap.ROUND } }

    // ---------------------------------------------------------------- loading
    LaunchedEffect(Unit) {
        withContext(Dispatchers.IO) { gfx.preloadAll() }
        loaded = true
        appear.animateTo(1f, tween(900, easing = FastOutSlowInEasing))
        withContext(Dispatchers.IO) { gfx.preloadBack() }
        backLoaded = true
        if (!e.prefs.hintShown) {
            delay(1800)
            e.prefs.hintShown = true
            // a gentle "peek" round the back, so the owner discovers the service panel
            flip.animateTo(38f, spring(dampingRatio = 0.7f, stiffness = 120f))
            e.haptics.tick(0.4f)
            flip.animateTo(0f, spring(dampingRatio = 0.55f, stiffness = 160f))
        }
    }
    LaunchedEffect(e.sceneIdx, photoVersion) {
        val i = e.sceneIdx
        sceneBmp = withContext(Dispatchers.IO) { gfx.scene(i) ?: gfx.scene(0) }
    }
    LaunchedEffect(Unit) {
        e.region // touch
        selAngle.forEach { (k, a) ->
            val idx = if (k == "region") e.regionIdx else e.sceneIdx
            a.snapTo(L.selPositions[idx])
        }
    }

    fun baseXf(): Xf {
        val w = screen.width.toFloat(); val h = screen.height.toFloat()
        val cover = max(w / CW, h / CH)
        val fit = min(w * 0.975f / L.radio.width(), h * 0.99f / L.radio.height())
        val s = min(cover, fit)
        return Xf(s, w / 2f - CW / 2f * s, h / 2f - CH / 2f * s)
    }

    /** Current camera: the base framing, dollied in around an anchor point. */
    fun xf(): Xf {
        val b = baseXf()
        val k = camK.value
        if (k <= 0.0005f || camMode == 0) return b
        val w = screen.width.toFloat(); val h = screen.height.toFloat()
        val ax: Float; val ay: Float; val z: Float; val tx: Float; val ty: Float
        when (camMode) {
            1 -> { ax = L.tune.cx; ay = L.tune.cy; z = 1.6f; tx = b.x(ax); ty = b.y(ay) }
            2 -> { ax = L.vol.cx; ay = L.vol.cy; z = 1.5f; tx = b.x(ax); ty = b.y(ay) }
            else -> {
                ax = L.plate.centerX(); ay = L.plate.centerY()
                z = min(w * 0.975f / (L.plate.width() * b.s), h * 0.975f / (L.plate.height() * b.s)).coerceAtLeast(1f)
                tx = w / 2f; ty = h / 2f
            }
        }
        val s = b.s * (1f + (z - 1f) * k)
        val sx = b.x(ax) + (tx - b.x(ax)) * k
        val sy = b.y(ay) + (ty - b.y(ay)) * k
        return Xf(s, sx - ax * s, sy - ay * s)
    }

    fun knobZoomIn(m: Int) {
        camJob[0]?.cancel()
        if (camK.value > 0.01f && camMode != m && camMode != 0) {
            camJob[0] = scope.launch { camK.animateTo(1f, spring(dampingRatio = 0.9f, stiffness = 260f)) }
            return
        }
        camMode = m
        camJob[0] = scope.launch { camK.animateTo(1f, spring(dampingRatio = 0.9f, stiffness = 260f)) }
    }

    fun knobZoomOutLater() {
        camJob[0]?.cancel()
        camJob[0] = scope.launch {
            delay(1400)
            camK.animateTo(0f, spring(dampingRatio = 1f, stiffness = 90f))
            camMode = 0
        }
    }

    fun flipTo(back: Boolean) {
        scope.launch {
            if (back && !backLoaded) return@launch
            camJob[0]?.cancel()
            if (camK.value > 0f) { camK.animateTo(0f, spring(dampingRatio = 1f, stiffness = 300f)) }
            camMode = 0
            flipped = back
            e.haptics.click(0.5f)
            flip.animateTo(if (back) 180f else 0f, spring(dampingRatio = 0.78f, stiffness = 170f))
            e.haptics.thud(0.35f)
            if (back) {
                // lean in so the service panel fills the screen
                camMode = 3
                camK.animateTo(1f, spring(dampingRatio = 0.92f, stiffness = 110f))
            }
        }
    }

    fun settleSelector(key: String, idx: Int) {
        scope.launch {
            selAngle.getValue(key).animateTo(L.selPositions[idx], spring(dampingRatio = 0.6f, stiffness = Spring.StiffnessMediumLow))
        }
        if (key == "region") e.setRegion(idx)
        else {
            val prev = e.sceneIdx
            e.setScene(idx)
            if (SCENES[idx] == "photo" && (!gfx.hasPhoto() || prev == idx)) onPickPhoto()
        }
    }

    Box(
        Modifier
            .fillMaxSize()
            .onSizeChanged { screen = it }
            .pointerInput(loaded, backLoaded) {
                if (!loaded) return@pointerInput
                awaitEachGesture {
                    val down = awaitFirstDown(requireUnconsumed = false)
                    if (flip.isRunning) return@awaitEachGesture
                    val t = xf()
                    val p0 = Offset(t.u(down.position.x), t.v(down.position.y))
                    var mode = Drag.NONE
                    var selKey = ""; var band = -1; var togKey = ""
                    if (!flipped) {
                        val dt = hypot(p0.x - L.tune.cx, p0.y - L.tune.cy)
                        val dv = hypot(p0.x - L.vol.cx, p0.y - L.vol.cy)
                        mode = when {
                            dt < L.tune.r * 1.45f -> Drag.TUNE
                            dv < L.vol.r * 2.1f -> Drag.VOL
                            RectF(L.badge).apply { inset(-L.cm * 0.6f, -L.cm * 0.6f) }.contains(p0.x, p0.y) -> Drag.BADGE
                            else -> Drag.NONE
                        }
                    } else {
                        L.toggles.values.firstOrNull { it.hit.contains(p0.x, p0.y) }?.let { mode = Drag.TOGGLE; togKey = it.key }
                        if (mode == Drag.NONE) L.selectors.values.firstOrNull { hypot(p0.x - it.cx, p0.y - it.cy) < L.cm * 2.3f }?.let { mode = Drag.SELECTOR; selKey = it.key }
                        if (mode == Drag.NONE) {
                            val i = L.eqX.indices.minByOrNull { abs(L.eqX[it] - p0.x) }!!
                            if (abs(L.eqX[i] - p0.x) < L.cm * 0.55f && p0.y > L.eqTop - L.cm * 0.7f && p0.y < L.eqBottom + L.cm * 0.7f) { mode = Drag.FADER; band = i }
                        }
                        if (mode == Drag.NONE) mode = Drag.TAP_BACK
                    }
                    if (mode == Drag.NONE) return@awaitEachGesture
                    down.consume()

                    when (mode) {
                        Drag.TUNE, Drag.VOL -> {
                            val k = if (mode == Drag.TUNE) L.tune else L.vol
                            knobZoomIn(if (mode == Drag.TUNE) 1 else 2)
                            var last = atan2(p0.y - k.cy, p0.x - k.cx)
                            var lastTick = floor(e.freq * 10f).toInt()
                            var lastVolTick = floor(e.volAngle / 12f).toInt()
                            var locked = e.nearestStation()?.let { abs(it.freq - e.freq) < 0.03f } ?: false
                            var atStop = false
                            while (true) {
                                val ev = awaitPointerEvent()
                                val ch: PointerInputChange = ev.changes.firstOrNull { it.id == down.id } ?: break
                                if (!ch.pressed) break
                                val tt = xf()
                                val q = Offset(tt.u(ch.position.x), tt.v(ch.position.y))
                                if (hypot(q.x - k.cx, q.y - k.cy) > k.r * 0.22f) {
                                    val a = atan2(q.y - k.cy, q.x - k.cx)
                                    val d = wrapDeg(((a - last) * 180f / PI).toFloat())
                                    last = a
                                    if (mode == Drag.TUNE) {
                                        val want = e.freq + d * MHZ_PER_DEG
                                        e.setFrequency(want)
                                        val stop = want <= FREQ_MIN || want >= FREQ_MAX
                                        if (stop && !atStop) e.haptics.thud(0.6f)
                                        atStop = stop
                                        val tk = floor(e.freq * 10f).toInt()
                                        if (tk != lastTick) { e.haptics.tick(0.32f); lastTick = tk }
                                        val st = e.nearestStation()
                                        val nowLocked = st != null && abs(st.freq - e.freq) < 0.03f
                                        if (nowLocked && !locked) e.haptics.click(0.75f)
                                        locked = nowLocked
                                    } else {
                                        val wasOn = e.poweredOn
                                        e.setVolumeAngle(e.volAngle + d)
                                        if (wasOn != e.poweredOn) e.haptics.thud(1f)
                                        val vt = floor(e.volAngle / 12f).toInt()
                                        if (vt != lastVolTick && e.poweredOn) { e.haptics.tick(0.18f + 0.3f * e.volAngle / VOL_MAX_ANGLE); lastVolTick = vt }
                                    }
                                }
                                ch.consume()
                            }
                            knobZoomOutLater()
                            if (mode == Drag.TUNE) {
                                // AFC: a slightly mistuned station is pulled in, as on the real thing
                                val st = e.nearestStation()
                                if (st != null && abs(st.freq - e.freq) in 0.005f..0.13f) {
                                    val from = e.freq
                                    val anim = Animatable(from)
                                    scope.launch {
                                        anim.animateTo(st.freq, tween(420, easing = FastOutSlowInEasing)) { e.setFrequency(value) }
                                        e.haptics.click(0.6f); e.commitFrequency()
                                    }
                                } else e.commitFrequency()
                            } else e.commitVolume()
                        }
                        Drag.BADGE -> {
                            var released = false
                            val res = withTimeoutOrNull(480L) {
                                while (true) {
                                    val ev = awaitPointerEvent()
                                    val ch = ev.changes.firstOrNull { it.id == down.id }
                                    if (ch == null || !ch.pressed || (ch.position - down.position).getDistance() > 30f) { released = true; break }
                                }
                                released
                            }
                            if (res == null) flipTo(true)
                        }
                        Drag.TOGGLE -> {
                            var moved = false
                            while (true) {
                                val ev = awaitPointerEvent()
                                val ch = ev.changes.firstOrNull { it.id == down.id } ?: break
                                if ((ch.position - down.position).getDistance() > 60f) moved = true
                                if (!ch.pressed) break
                            }
                            if (!moved) {
                                e.haptics.thud(0.9f)
                                when (togKey) {
                                    "transistor" -> e.switchTransistor(!e.transistor)
                                    "poor" -> e.switchPoorSignal(!e.poorSignal)
                                    "vibe" -> e.switchVibration(!e.vibration)
                                    "labels" -> e.switchDialLabels(!e.dialLabels)
                                }
                            }
                        }
                        Drag.SELECTOR -> {
                            val sel = L.selectors.getValue(selKey)
                            val anim = selAngle.getValue(selKey)
                            // tap on a printed position label selects it directly
                            val labelHit = sel.labelPos.indexOfFirst { hypot(p0.x - it.first, p0.y - it.second) < L.cm * 0.55f }
                            var last = atan2(p0.y - sel.cy, p0.x - sel.cx)
                            var ang = anim.value
                            var moved = false
                            fun detentIndex(a: Float) = L.selPositions.indices.minByOrNull { abs(L.selPositions[it] - a) }!!
                            var lastDet = detentIndex(ang)
                            while (true) {
                                val ev = awaitPointerEvent()
                                val ch = ev.changes.firstOrNull { it.id == down.id } ?: break
                                if (!ch.pressed) break
                                val tt = xf()
                                val q = Offset(tt.u(ch.position.x), tt.v(ch.position.y))
                                if ((ch.position - down.position).getDistance() > 18f) moved = true
                                if (moved && hypot(q.x - sel.cx, q.y - sel.cy) > L.cm * 0.3f) {
                                    val a = atan2(q.y - sel.cy, q.x - sel.cx)
                                    ang = (ang + wrapDeg(((a - last) * 180f / PI).toFloat())).coerceIn(L.selPositions.first(), L.selPositions.last())
                                    last = a
                                    scope.launch { anim.snapTo(ang) }
                                    val det = detentIndex(ang)
                                    if (det != lastDet) { e.haptics.click(0.7f); lastDet = det }
                                }
                                ch.consume()
                            }
                            val idx = if (!moved && labelHit >= 0) labelHit else detentIndex(ang)
                            if (!moved && labelHit >= 0) e.haptics.click(0.8f)
                            settleSelector(selKey, idx)
                        }
                        Drag.FADER -> {
                            var lastDb = e.eq[band].roundToInt()
                            val travel = L.eqMid - L.eqTop
                            val startDb = e.eq[band]
                            while (true) {
                                val ev = awaitPointerEvent()
                                val ch = ev.changes.firstOrNull { it.id == down.id } ?: break
                                if (!ch.pressed) break
                                val q = Offset(t.u(ch.position.x), t.v(ch.position.y))
                                var db = (startDb - (q.y - p0.y) / travel * 12f).coerceIn(-12f, 12f)
                                if (abs(db) < 0.6f) db = 0f   // centre detent
                                e.setEq(band, db)
                                val r = db.roundToInt()
                                if (r != lastDb) { if (r == 0) e.haptics.click(0.7f) else e.haptics.tick(0.3f); lastDb = r }
                                ch.consume()
                            }
                            e.commitEq(band)
                        }
                        Drag.TAP_BACK -> {
                            var moved = false
                            while (true) {
                                val ev = awaitPointerEvent()
                                val ch = ev.changes.firstOrNull { it.id == down.id } ?: break
                                if ((ch.position - down.position).getDistance() > 40f) moved = true
                                if (!ch.pressed) break
                            }
                            if (!moved) flipTo(false)
                        }
                        else -> {}
                    }
                }
            }
    ) {
        // ------------------------------------------------ backdrop
        Canvas(Modifier.fillMaxSize()) {
            val b = sceneBmp ?: return@Canvas
            val w = this.size.width; val h = this.size.height
            val t = xf()
            val cover = max(w / CW, h / CH)
            if (b.width.toFloat() / b.height > CW / CH * 1.02f || b.width.toFloat() / b.height < CW / CH * 0.98f || t.s < cover - 0.001f) {
                // free-form photo or unusual screen: centre-crop to fill
                val sc = max(w / b.width, h / b.height)
                val dw = b.width * sc; val dh = b.height * sc
                drawIntoCanvas { it.nativeCanvas.drawBitmap(b, null, RectF((w - dw) / 2, (h - dh) / 2, (w + dw) / 2, (h + dh) / 2), plain) }
            } else {
                drawIntoCanvas { it.nativeCanvas.drawBitmap(b, null, RectF(t.x(0f), t.y(0f), t.x(CW), t.y(CH)), plain) }
            }
        }
        if (loaded) {
            // ------------------------------------------------ contact shadow (stays on the ground while the radio turns)
            Canvas(Modifier.fillMaxSize().graphicsLayer { alpha = appear.value * (1f - 0.25f * kotlin.math.sin(flip.value / 180f * PI).toFloat()) }) {
                val t = xf()
                plain.alpha = 255
                drawIntoCanvas { it.nativeCanvas.drawBitmap(gfx.shadow, null, t.rect(L.shadow), plain) }
            }
            // ------------------------------------------------ the radio
            Canvas(
                Modifier
                    .fillMaxSize()
                    .graphicsLayer {
                        val t = xf()
                        val rot = flip.value
                        rotationY = if (rot <= 90f) rot else rot - 180f
                        cameraDistance = 22f * density
                        val lift = kotlin.math.sin(rot / 180f * PI).toFloat()
                        scaleX = 0.985f + 0.015f * appear.value - 0.05f * lift
                        scaleY = scaleX
                        alpha = appear.value
                        transformOrigin = TransformOrigin(
                            t.x(L.radio.centerX()) / max(1f, screen.width.toFloat()),
                            t.y(L.radio.centerY()) / max(1f, screen.height.toFloat())
                        )
                    }
            ) {
                val t = xf()
                paint.colorFilter = gradeFilter(e.sceneIdx)
                if (flip.value <= 90f) drawFront(gfx, t, paint, addPaint, ink, pencil)
                else if (backLoaded) drawBack(gfx, t, paint) { k -> selAngle.getValue(k).value }
            }
        }
    }
}

private fun DrawScope.blit(b: Bitmap, r: RectF, p: Paint) = drawIntoCanvas { it.nativeCanvas.drawBitmap(b, null, r, p) }

private fun DrawScope.drawFront(gfx: Gfx, t: Xf, paint: Paint, add: Paint, ink: Paint, pencil: Paint) {
    val e = RadioEngine
    val L = gfx.layout
    blit(gfx.radio, t.rect(L.radio), paint)
    // knobs
    val tuneAngle = (e.freq - FREQ_MIN) / MHZ_PER_DEG
    blit(gfx.knobTune(knobFrame(tuneAngle, L.tune.pitch, L.tune.frames)), t.rect(L.tune.rect), paint)
    blit(gfx.knobVol(knobFrame(e.volAngle, L.vol.pitch, L.vol.frames)), t.rect(L.vol.rect), paint)

    val win = t.rect(L.dialWin)
    drawIntoCanvas { c ->
        val nc = c.nativeCanvas
        nc.save()
        nc.clipRect(win)
        if (e.dialLabels) {
            // pencil marks where the owner found stations
            pencil.strokeWidth = max(1.2f, 2.4f * t.s)
            for (d in e.region.dial) {
                val x = t.x(L.needleXFor(d.freq))
                val j = ((d.station.id.hashCode() % 7) / 7f) * 0.18f
                nc.drawLine(x + j * t.s * 4, t.y(L.tickTop + (L.tickBottom - L.tickTop) * (0.1f + j)), x - j * t.s * 3, t.y(L.tickBottom), pencil)
            }
            // station name printed in the blank left of the dial when you're on it
            val st = e.nearestStation()
            if (st != null) {
                val lock = smoothstep(0.09f, 0.025f, abs(st.freq - e.freq))
                if (lock > 0.01f) {
                    val r = t.rect(L.dialLabel)
                    val name = st.station.label.uppercase()
                    ink.alpha = (lock * 225).toInt()
                    ink.textSize = r.height() * 0.42f
                    ink.letterSpacing = 0.06f
                    val maxW = r.width() * 0.94f
                    val w = ink.measureText(name)
                    if (w > maxW) ink.textSize *= maxW / w
                    nc.drawText(name, r.centerX(), r.top + r.height() * 0.52f, ink)
                    ink.textSize = r.height() * 0.21f
                    ink.letterSpacing = 0.18f
                    nc.drawText(String.format(java.util.Locale.US, "%.1f MC", st.freq), r.centerX(), r.top + r.height() * 0.80f, ink)
                }
            }
        }
        // the needle, behind the glass
        val dx = L.needleXFor(e.freq) - L.needleX0
        val nr = t.rect(L.needle, dx)
        nc.drawBitmap(gfx.needle, null, nr, paint)
        nc.restore()
        // glass reflection passes over the needle
        nc.save()
        nc.clipRect(RectF(nr.left - 2f, win.top, nr.right + 2f, win.bottom))
        nc.drawBitmap(gfx.sheen, null, win, add)
        nc.restore()
    }
}

private fun DrawScope.drawBack(gfx: Gfx, t: Xf, paint: Paint, selAngle: (String) -> Float) {
    val e = RadioEngine
    val L = gfx.layout
    blit(gfx.back, t.rect(L.back), paint)
    for ((k, tg) in L.toggles) {
        val on = when (k) { "transistor" -> e.transistor; "poor" -> e.poorSignal; "vibe" -> e.vibration; else -> e.dialLabels }
        blit(gfx.toggle(k, on), t.rect(tg.rect), paint)
    }
    for ((k, s) in L.selectors) blit(gfx.selector(k, selAngle(k)), t.rect(s.rect), paint)
    val travel = L.eqMid - L.eqTop
    for (i in L.eqX.indices) {
        val dy = -(e.eq[i] / 12f) * travel
        blit(gfx.fader, t.rect(L.fader, L.eqX[i] - L.eqX[0], dy), paint)
    }
}
