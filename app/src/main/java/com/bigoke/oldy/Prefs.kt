package com.bigoke.oldy

import android.content.Context

class Prefs(context: Context) {
    private val sp = context.getSharedPreferences("oldy", Context.MODE_PRIVATE)

    var frequency: Float
        get() = sp.getFloat("freq", 94.7f)
        set(v) = sp.edit().putFloat("freq", v).apply()
    var volumeAngle: Float
        get() = sp.getFloat("volAngle", 150f)
        set(v) = sp.edit().putFloat("volAngle", v).apply()
    var region: Int
        get() = sp.getInt("region", 0)
        set(v) = sp.edit().putInt("region", v).apply()
    var scene: Int
        get() = sp.getInt("scene", 0)
        set(v) = sp.edit().putInt("scene", v).apply()
    var transistor: Boolean
        get() = sp.getBoolean("transistor", false)
        set(v) = sp.edit().putBoolean("transistor", v).apply()
    var poorSignal: Boolean
        get() = sp.getBoolean("poor", false)
        set(v) = sp.edit().putBoolean("poor", v).apply()
    var vibration: Boolean
        get() = sp.getBoolean("vibe", true)
        set(v) = sp.edit().putBoolean("vibe", v).apply()
    var dialLabels: Boolean
        get() = sp.getBoolean("labels", true)
        set(v) = sp.edit().putBoolean("labels", v).apply()
    var hintShown: Boolean
        get() = sp.getBoolean("hint", false)
        set(v) = sp.edit().putBoolean("hint", v).apply()

    fun eq(): FloatArray = FloatArray(7) { sp.getFloat("eq$it", 0f) }
    fun setEq(i: Int, v: Float) = sp.edit().putFloat("eq$i", v).apply()

    fun cachedStream(id: String): String? {
        val t = sp.getLong("st_t_$id", 0)
        if (System.currentTimeMillis() - t > 5L * 24 * 3600 * 1000) return null
        return sp.getString("st_u_$id", null)
    }
    fun cacheStream(id: String, url: String?) {
        val e = sp.edit()
        if (url == null) e.remove("st_u_$id").remove("st_t_$id")
        else e.putString("st_u_$id", url).putLong("st_t_$id", System.currentTimeMillis())
        e.apply()
    }
}
