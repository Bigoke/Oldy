package com.bigoke.oldy

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.RectF
import android.net.Uri
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import kotlin.math.abs
import kotlin.math.max

/** All geometry is in "canvas units": the 2800 x 1284 frame the photographs were rendered in. */
const val CW = 2800f
const val CH = 1284f

class Knob(val rect: RectF, val cx: Float, val cy: Float, val r: Float, val pitch: Float, val frames: Int)
class Selector(val key: String, val rect: RectF, val cx: Float, val cy: Float, val labels: List<String>,
               val labelPos: List<Pair<Float, Float>>, val frameAngles: List<Int>)
class Toggle(val key: String, val rect: RectF, val hit: RectF)

class Layout(private val o: JSONObject) {
    private fun r(a: JSONArray) = RectF(a.getDouble(0).toFloat(), a.getDouble(1).toFloat(), a.getDouble(2).toFloat(), a.getDouble(3).toFloat())
    private fun f(k: String) = o.getDouble(k).toFloat()
    val radio = r(o.getJSONArray("radio"))
    val shadow = r(o.getJSONArray("shadow"))
    val back = r(o.getJSONArray("back"))
    val tune = knob(o.getJSONObject("knob_tune"))
    val vol = knob(o.getJSONObject("knob_vol"))
    val needle = r(o.getJSONArray("needle"))
    val needleX0 = f("needle_x0")
    val x88 = f("x88")
    val x108 = f("x108")
    val dialWin = r(o.getJSONArray("dialwin"))
    val dialLabel = r(o.getJSONArray("dial_label"))
    val tickTop = o.getJSONArray("tick_band").getDouble(0).toFloat()
    val tickBottom = o.getJSONArray("tick_band").getDouble(1).toFloat()
    val badge = r(o.getJSONArray("badge"))
    val plate = r(o.getJSONArray("plate"))
    val cm = f("cm")
    val fader = r(o.getJSONArray("fader"))
    val eqX: List<Float> = o.getJSONArray("eq_x").let { a -> List(a.length()) { a.getDouble(it).toFloat() } }
    val eqTop = f("eq_top")
    val eqBottom = f("eq_bottom")
    val eqMid = (eqTop + eqBottom) / 2f
    val selPositions: List<Float> = o.getJSONArray("sel_positions").let { a -> List(a.length()) { a.getDouble(it).toFloat() } }
    val selectors: Map<String, Selector> = o.getJSONObject("selectors").let { s ->
        s.keys().asSequence().associateWith { k ->
            val j = s.getJSONObject(k)
            val lp = j.getJSONArray("lpos")
            val la = j.getJSONArray("labels")
            val fa = j.getJSONArray("angles")
            Selector(k, r(j.getJSONArray("rect")), j.getDouble("cx").toFloat(), j.getDouble("cy").toFloat(),
                List(la.length()) { la.getString(it) },
                List(lp.length()) { lp.getJSONArray(it).let { p -> p.getDouble(0).toFloat() to p.getDouble(1).toFloat() } },
                List(fa.length()) { fa.getInt(it) })
        }
    }
    val toggles: Map<String, Toggle> = o.getJSONObject("toggles").let { s ->
        s.keys().asSequence().associateWith { k ->
            val j = s.getJSONObject(k); Toggle(k, r(j.getJSONArray("rect")), r(j.getJSONArray("hit")))
        }
    }

    private fun knob(j: JSONObject) = Knob(r(j.getJSONArray("rect")), j.getDouble("cx").toFloat(), j.getDouble("cy").toFloat(),
        j.getDouble("r").toFloat(), j.getDouble("pitch").toFloat(), j.getInt("frames"))

    fun needleXFor(freq: Float) = x88 + (freq - 88f) / 20f * (x108 - x88)
}

val SCENES = listOf("studio", "morning", "sunset", "night", "bushveld", "beach", "lounge", "photo")

class Gfx(private val context: Context) {
    val layout = Layout(JSONObject(context.assets.open("gfx/layout.json").bufferedReader().use { it.readText() }))
    private val cache = HashMap<String, Bitmap>()

    fun bmp(name: String): Bitmap = synchronized(cache) {
        cache.getOrPut(name) {
            context.assets.open("gfx/$name").use {
                BitmapFactory.decodeStream(it, null, BitmapFactory.Options().apply { inPreferredConfig = Bitmap.Config.ARGB_8888 })!!
            }
        }
    }

    val radio get() = bmp("radio.webp")
    val shadow get() = bmp("shadow.webp")
    val back get() = bmp("back.webp")
    val needle get() = bmp("needle.webp")
    val sheen get() = bmp("dial_sheen.webp")
    val fader get() = bmp("fader.webp")
    fun knobTune(i: Int) = bmp("knob_tune_$i.webp")
    fun knobVol(i: Int) = bmp("knob_vol_$i.webp")
    fun toggle(key: String, on: Boolean) = bmp("tog_${key}_${if (on) "on" else "off"}.webp")
    fun selector(key: String, angle: Float): Bitmap {
        val sel = layout.selectors.getValue(key)
        val a = sel.frameAngles.minByOrNull { abs(it - angle) } ?: 0
        return bmp("sel_${key}_${a}.webp")
    }

    fun preloadAll() {
        listOf("radio.webp", "shadow.webp", "needle.webp", "dial_sheen.webp").forEach { bmp(it) }
        for (i in 0 until layout.tune.frames) knobTune(i)
        for (i in 0 until layout.vol.frames) knobVol(i)
    }

    fun preloadBack() {
        bmp("back.webp"); bmp("fader.webp")
        layout.toggles.keys.forEach { toggle(it, true); toggle(it, false) }
        layout.selectors.values.forEach { s -> s.frameAngles.forEach { bmp("sel_${s.key}_$it.webp") } }
    }

    private val sceneCache = HashMap<Int, Bitmap>()
    fun scene(i: Int): Bitmap? = synchronized(sceneCache) {
        sceneCache[i]?.let { return it }
        val b = if (SCENES[i] == "photo") userPhoto() else
            context.assets.open("gfx/bg_${SCENES[i]}.jpg").use { BitmapFactory.decodeStream(it) }
        if (b != null) {
            // keep at most two backdrops in memory
            if (sceneCache.size >= 2) sceneCache.keys.firstOrNull { it != i }?.let { sceneCache.remove(it) }
            sceneCache[i] = b
        }
        b
    }

    fun invalidatePhoto() = synchronized(sceneCache) { sceneCache.remove(SCENES.indexOf("photo")) }

    private val photoFile get() = File(context.filesDir, "backdrop.jpg")
    fun hasPhoto() = photoFile.exists()
    private fun userPhoto(): Bitmap? = if (photoFile.exists()) BitmapFactory.decodeFile(photoFile.absolutePath) else null

    /** Copies the chosen gallery photo into app storage, scaled to the backdrop resolution. */
    fun importPhoto(uri: Uri): Boolean = runCatching {
        val opts = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        context.contentResolver.openInputStream(uri)?.use { BitmapFactory.decodeStream(it, null, opts) }
        var sample = 1
        while (max(opts.outWidth, opts.outHeight) / (sample * 2) >= 2800) sample *= 2
        val b = context.contentResolver.openInputStream(uri)?.use {
            BitmapFactory.decodeStream(it, null, BitmapFactory.Options().apply { inSampleSize = sample })
        } ?: return false
        val rotated = applyExif(uri, b)
        photoFile.outputStream().use { rotated.compress(Bitmap.CompressFormat.JPEG, 92, it) }
        invalidatePhoto()
        true
    }.getOrDefault(false)

    private fun applyExif(uri: Uri, b: Bitmap): Bitmap = runCatching {
        val exif = context.contentResolver.openInputStream(uri)?.use { android.media.ExifInterface(it) } ?: return b
        val deg = when (exif.getAttributeInt(android.media.ExifInterface.TAG_ORIENTATION, 1)) {
            6 -> 90f; 3 -> 180f; 8 -> 270f; else -> 0f
        }
        if (deg == 0f) b else Bitmap.createBitmap(b, 0, 0, b.width, b.height, android.graphics.Matrix().apply { postRotate(deg) }, true)
    }.getOrDefault(b)
}
