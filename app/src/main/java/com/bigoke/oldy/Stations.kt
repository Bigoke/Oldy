package com.bigoke.oldy

import android.content.Context
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder
import kotlin.math.abs

data class Station(val id: String, val name: String, val queries: List<String>, val label: String)
data class DialStation(val freq: Float, val station: Station)
data class Region(val id: String, val name: String, val dial: List<DialStation>) {
    fun nearest(f: Float): DialStation? = dial.minByOrNull { abs(it.freq - f) }
}

object StationBook {
    lateinit var regions: List<Region>
        private set

    fun load(context: Context) {
        if (::regions.isInitialized) return
        val json = JSONObject(context.assets.open("stations.json").bufferedReader().use { it.readText() })
        val st = HashMap<String, Station>()
        val arr = json.getJSONArray("stations")
        for (i in 0 until arr.length()) {
            val o = arr.getJSONObject(i)
            val q = o.getJSONArray("q")
            st[o.getString("id")] = Station(
                o.getString("id"), o.getString("name"),
                List(q.length()) { q.getString(it) }, o.optString("label", o.getString("name"))
            )
        }
        val ra = json.getJSONArray("regions")
        regions = List(ra.length()) { i ->
            val r = ra.getJSONObject(i)
            val d = r.getJSONArray("dial")
            Region(r.getString("id"), r.getString("name"), List(d.length()) { k ->
                val e = d.getJSONObject(k)
                DialStation(e.getDouble("f").toFloat(), st.getValue(e.getString("s")))
            })
        }
    }
}

/**
 * Finds a live internet stream for a station via the free, open Radio Browser directory
 * (https://www.radio-browser.info). Results are cached for a few days.
 */
class StreamResolver(private val prefs: Prefs) {
    private val hosts = listOf(
        "https://all.api.radio-browser.info",
        "https://de1.api.radio-browser.info",
        "https://nl1.api.radio-browser.info",
        "https://at1.api.radio-browser.info",
        "https://fi1.api.radio-browser.info"
    )
    private val bad = HashSet<String>()

    suspend fun resolve(station: Station, skipCache: Boolean = false): String? = withContext(Dispatchers.IO) {
        if (!skipCache) prefs.cachedStream(station.id)?.let { if (it !in bad) return@withContext it }
        for (q in station.queries) {
            val cands = search(q) ?: continue
            val best = pick(station, q, cands)
            if (best != null) {
                prefs.cacheStream(station.id, best.first)
                countClick(best.second)
                return@withContext best.first
            }
        }
        null
    }

    fun markBad(station: Station, url: String) {
        bad += url
        prefs.cacheStream(station.id, null)
    }

    private fun norm(s: String) = s.lowercase().replace(Regex("[^a-z0-9]"), "")

    private fun pick(station: Station, q: String, arr: JSONArray): Pair<String, String>? {
        val nq = norm(q)
        var best: Pair<String, String>? = null
        var bestScore = Int.MIN_VALUE
        for (i in 0 until arr.length()) {
            val o = arr.getJSONObject(i)
            val url = o.optString("url_resolved").ifBlank { o.optString("url") }
            if (url.isBlank() || url in bad) continue
            if (o.optInt("lastcheckok", 1) != 1) continue
            val name = norm(o.optString("name"))
            var score = o.optInt("clickcount", 0) / 10 + o.optInt("votes", 0) / 20
            if (name == nq) score += 400
            else if (name.startsWith(nq)) score += 200
            else if (name.contains(nq)) score += 100 else score -= 300
            if (name.contains("stasie2") || name.contains("gold") && !nq.contains("gold")) score -= 150
            val codec = o.optString("codec").lowercase()
            if (codec.contains("aac") || codec.contains("mp3")) score += 20
            if (o.optInt("bitrate", 0) in 64..192) score += 10
            if (url.startsWith("https")) score += 5
            if (score > bestScore) { bestScore = score; best = url to o.optString("stationuuid") }
        }
        return if (bestScore > -100) best else null
    }

    private fun search(q: String): JSONArray? {
        val path = "/json/stations/search?countrycode=ZA&hidebroken=true&order=clickcount&reverse=true&limit=12&name=" +
                URLEncoder.encode(q, "UTF-8")
        for (h in hosts) {
            val r = runCatching { get(h + path) }.getOrNull() ?: continue
            return runCatching { JSONArray(r) }.getOrNull()
        }
        return null
    }

    private fun countClick(uuid: String) {
        if (uuid.isBlank()) return
        runCatching { get(hosts[0] + "/json/url/" + uuid) }
    }

    private fun get(url: String): String {
        val c = URL(url).openConnection() as HttpURLConnection
        c.connectTimeout = 6000; c.readTimeout = 8000
        c.setRequestProperty("User-Agent", "Oldy/1.0 (Android; github.com/Bigoke/Oldy)")
        try {
            if (c.responseCode !in 200..299) throw IllegalStateException("http ${c.responseCode}")
            return c.inputStream.bufferedReader().use { it.readText() }
        } finally { c.disconnect() }
    }
}
