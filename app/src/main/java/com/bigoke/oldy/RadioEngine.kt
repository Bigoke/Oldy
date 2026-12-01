package com.bigoke.oldy

import android.annotation.SuppressLint
import android.content.Context
import androidx.annotation.OptIn
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.media3.common.AudioAttributes
import androidx.media3.common.C
import androidx.media3.common.MediaItem
import androidx.media3.common.MediaMetadata
import androidx.media3.common.PlaybackException
import androidx.media3.common.Player
import androidx.media3.common.util.UnstableApi
import androidx.media3.exoplayer.DefaultRenderersFactory
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.exoplayer.audio.AudioSink
import androidx.media3.exoplayer.audio.DefaultAudioSink
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import java.util.Locale
import kotlin.math.abs

const val FREQ_MIN = 87.5f
const val FREQ_MAX = 108.5f
const val VOL_MAX_ANGLE = 300f
const val VOL_OFF_ANGLE = 7f

/** The radio's "electronics": tuning, power, stream switching, signal simulation. */
@SuppressLint("StaticFieldLeak")
object RadioEngine {
    lateinit var app: Context; private set
    lateinit var prefs: Prefs; private set
    lateinit var haptics: Haptics; private set
    private lateinit var resolver: StreamResolver
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)

    var player: ExoPlayer? = null; private set
    private val static = StaticEngine()
    private val weather = SignalWeather()

    // ---- observable state
    var freq by mutableFloatStateOf(94.7f); private set
    var volAngle by mutableFloatStateOf(150f); private set
    var regionIdx by mutableIntStateOf(0); private set
    var sceneIdx by mutableIntStateOf(0); private set
    var transistor by mutableStateOf(true); private set
    var poorSignal by mutableStateOf(false); private set
    var vibration by mutableStateOf(true); private set
    var dialLabels by mutableStateOf(true); private set
    val eq = mutableStateListOf(0f, 0f, 0f, 0f, 0f, 0f, 0f)
    var tuned by mutableStateOf<DialStation?>(null); private set   // station currently audible / being received
    var signal by mutableFloatStateOf(0f); private set              // 0..1 what the listener hears

    private var current: DialStation? = null
    private var currentUrl: String? = null
    private var ready = false
    private var retried = false
    private var switchJob: Job? = null
    private var pendingId: String? = "__none__"
    private var userMuted = false
    private var initialised = false

    val region: Region get() = StationBook.regions[regionIdx]
    val poweredOn: Boolean get() = volAngle >= VOL_OFF_ANGLE
    val volume: Float get() = if (!poweredOn) 0f else (((volAngle - VOL_OFF_ANGLE) / (VOL_MAX_ANGLE - VOL_OFF_ANGLE)).coerceIn(0f, 1f)).let { it * it * 0.92f + it * 0.08f }

    fun init(context: Context) {
        if (initialised) return
        initialised = true
        app = context.applicationContext
        prefs = Prefs(app); haptics = Haptics(app); resolver = StreamResolver(prefs)
        StationBook.load(app)
        freq = prefs.frequency.coerceIn(FREQ_MIN, FREQ_MAX)
        volAngle = prefs.volumeAngle.coerceIn(0f, VOL_MAX_ANGLE)
        regionIdx = prefs.region.coerceIn(0, StationBook.regions.size - 1)
        sceneIdx = prefs.scene.coerceIn(0, SCENES.size - 1)
        transistor = prefs.transistor; poorSignal = prefs.poorSignal
        vibration = prefs.vibration; dialLabels = prefs.dialLabels
        haptics.enabled = vibration
        val e = prefs.eq(); for (i in 0 until 7) { eq[i] = e[i]; DspParams.setEq(i, e[i]) }
        DspParams.enableTransistor(transistor)
        ensurePlayer()
        if (poweredOn) static.start()
        retarget()
        scope.launch { audioLoop() }
    }

    @OptIn(UnstableApi::class)
    fun ensurePlayer(): ExoPlayer {
        player?.let { return it }
        val rf = object : DefaultRenderersFactory(app) {
            override fun buildAudioSink(context: Context, enableFloatOutput: Boolean, enableAudioTrackPlaybackParams: Boolean): AudioSink =
                DefaultAudioSink.Builder(context).setAudioProcessors(arrayOf(RadioAudioProcessor())).build()
        }
        val p = ExoPlayer.Builder(app, rf)
            .setAudioAttributes(AudioAttributes.Builder().setUsage(C.USAGE_MEDIA).setContentType(C.AUDIO_CONTENT_TYPE_MUSIC).build(), true)
            .setWakeMode(C.WAKE_MODE_NETWORK)
            .setHandleAudioBecomingNoisy(true)
            .build()
        p.volume = 0f
        p.addListener(object : Player.Listener {
            override fun onIsPlayingChanged(isPlaying: Boolean) { if (isPlaying) ready = true }
            override fun onPlaybackStateChanged(state: Int) {
                if (state == Player.STATE_BUFFERING) ready = false
                if (state == Player.STATE_READY && p.isPlaying) ready = true
            }
            override fun onPlayWhenReadyChanged(playWhenReady: Boolean, reason: Int) {
                if (reason == Player.PLAY_WHEN_READY_CHANGE_REASON_USER_REQUEST ||
                    reason == Player.PLAY_WHEN_READY_CHANGE_REASON_AUDIO_FOCUS_LOSS ||
                    reason == Player.PLAY_WHEN_READY_CHANGE_REASON_AUDIO_BECOMING_NOISY) {
                    userMuted = !playWhenReady && current != null
                }
            }
            override fun onPlayerError(error: PlaybackException) {
                ready = false
                val st = current ?: return
                currentUrl?.let { resolver.markBad(st.station, it) }
                if (!retried) { retried = true; startStation(st, skipCache = true) }
            }
        })
        player = p
        return p
    }

    // ---------------------------------------------------------------- controls
    fun setFrequency(f: Float) {
        freq = f.coerceIn(FREQ_MIN, FREQ_MAX)
        retarget()
    }

    fun commitFrequency() { prefs.frequency = freq }

    fun setVolumeAngle(a: Float) {
        val wasOn = poweredOn
        volAngle = a.coerceIn(0f, VOL_MAX_ANGLE)
        if (poweredOn != wasOn) {
            if (poweredOn) { static.start(); userMuted = false; retarget() } else { static.level = 0f; static.stop(); stopStation() }
        }
    }
    fun commitVolume() { prefs.volumeAngle = volAngle }

    fun setRegion(i: Int) {
        if (i == regionIdx) return
        regionIdx = i; prefs.region = i; retarget()
    }
    fun setScene(i: Int) { sceneIdx = i; prefs.scene = i }
    fun switchTransistor(on: Boolean) { transistor = on; prefs.transistor = on; DspParams.enableTransistor(on) }
    fun switchPoorSignal(on: Boolean) { poorSignal = on; prefs.poorSignal = on }
    fun switchVibration(on: Boolean) { vibration = on; prefs.vibration = on; haptics.enabled = on }
    fun switchDialLabels(on: Boolean) { dialLabels = on; prefs.dialLabels = on }
    fun setEq(i: Int, db: Float) { eq[i] = db; DspParams.setEq(i, db) }
    fun commitEq(i: Int) { prefs.setEq(i, eq[i]) }

    fun nearestStation(): DialStation? = region.nearest(freq)

    // ---------------------------------------------------------------- station switching
    private fun retarget() {
        val near = region.nearest(freq)
        val target = if (poweredOn && near != null && abs(near.freq - freq) < 0.24f) near else null
        val id = target?.let { "${regionIdx}_${it.station.id}" }
        if (id == pendingId) return
        pendingId = id
        switchJob?.cancel()
        switchJob = scope.launch {
            delay(if (target == null) 700 else 140)
            if (target == null) stopStation()
            else if (current?.station?.id != target.station.id || player?.isPlaying != true) startStation(target)
        }
    }

    private fun startStation(st: DialStation, skipCache: Boolean = false) {
        if (!skipCache) retried = false
        current = st; ready = false; tuned = st
        val p = ensurePlayer()
        p.stop()
        scope.launch {
            val url = resolver.resolve(st.station, skipCache)
            if (current !== st) return@launch
            currentUrl = url
            if (url == null) return@launch   // off-air: only static
            val meta = MediaMetadata.Builder()
                .setTitle(st.station.name)
                .setArtist(String.format(Locale.US, "%.1f MHz  ·  Oldy", st.freq))
                .setStation(st.station.name)
                .build()
            p.setMediaItem(MediaItem.Builder().setUri(url).setMediaMetadata(meta).build())
            p.prepare()
            p.playWhenReady = !userMuted
        }
    }

    private fun stopStation() {
        current = null; currentUrl = null; ready = false; tuned = null
        player?.let { it.stop(); it.clearMediaItems() }
    }

    fun shutdown() {
        static.stop()
        player?.release(); player = null
    }

    // ---------------------------------------------------------------- signal + mixing loop
    private suspend fun audioLoop() {
        var last = System.nanoTime()
        var smoothSignal = 0f
        while (scope.isActive) {
            delay(16)
            val now = System.nanoTime(); val dt = (now - last) / 1e9; last = now
            val vol = if (userMuted) 0f else volume
            val st = current
            val dist = st?.let { abs(it.freq - freq) } ?: 1f
            val tuning = smoothstep(0.23f, 0.035f, dist)
            val q = if (poorSignal) weather.step(dt) else 1f
            val target = if (st != null && ready) tuning else 0f
            smoothSignal += (target - smoothSignal) * (1 - kotlin.math.exp(-dt / 0.12)).toFloat()
            signal = smoothSignal * q
            player?.volume = (vol * smoothSignal * q).coerceIn(0f, 1f)
            val hiss = if (st != null && ready) (1f - smoothSignal * q) else 1f
            static.detune = 1f - tuning
            static.level = vol * (0.34f * hiss + if (poorSignal) 0.05f * (1 - q) else 0f)
        }
    }
}
