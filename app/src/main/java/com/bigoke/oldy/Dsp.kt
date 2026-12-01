package com.bigoke.oldy

import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioTrack
import androidx.annotation.OptIn
import androidx.media3.common.C
import androidx.media3.common.audio.AudioProcessor
import androidx.media3.common.audio.BaseAudioProcessor
import androidx.media3.common.util.UnstableApi
import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.exp
import kotlin.math.max
import kotlin.math.pow
import kotlin.math.sin
import kotlin.math.sqrt
import kotlin.math.tanh
import kotlin.random.Random

/** Shared, lock-free settings read by the audio threads. */
object DspParams {
    @Volatile var eq = FloatArray(7)
    @Volatile var transistor = true
    @Volatile var version = 0
    val bands = floatArrayOf(60f, 150f, 400f, 1000f, 2400f, 6000f, 15000f)
    fun setEq(i: Int, db: Float) { val e = eq.copyOf(); e[i] = db; eq = e; version++ }
    fun enableTransistor(on: Boolean) { transistor = on; version++ }
}

class Biquad {
    private var b0 = 1.0; private var b1 = 0.0; private var b2 = 0.0; private var a1 = 0.0; private var a2 = 0.0
    private var z1 = DoubleArray(8); private var z2 = DoubleArray(8)

    fun peaking(fs: Double, f0: Double, q: Double, db: Double) {
        val a = 10.0.pow(db / 40.0); val w = 2 * PI * f0 / fs; val al = sin(w) / (2 * q)
        val a0 = 1 + al / a
        set((1 + al * a) / a0, (-2 * cos(w)) / a0, (1 - al * a) / a0, (-2 * cos(w)) / a0, (1 - al / a) / a0)
    }
    fun lowpass(fs: Double, f0: Double, q: Double) {
        val w = 2 * PI * f0 / fs; val al = sin(w) / (2 * q); val c = cos(w); val a0 = 1 + al
        set((1 - c) / 2 / a0, (1 - c) / a0, (1 - c) / 2 / a0, -2 * c / a0, (1 - al) / a0)
    }
    fun highpass(fs: Double, f0: Double, q: Double) {
        val w = 2 * PI * f0 / fs; val al = sin(w) / (2 * q); val c = cos(w); val a0 = 1 + al
        set((1 + c) / 2 / a0, -(1 + c) / a0, (1 + c) / 2 / a0, -2 * c / a0, (1 - al) / a0)
    }
    private fun set(nb0: Double, nb1: Double, nb2: Double, na1: Double, na2: Double) {
        b0 = nb0; b1 = nb1; b2 = nb2; a1 = na1; a2 = na2
    }
    fun reset() { z1.fill(0.0); z2.fill(0.0) }
    /** Transposed direct form II, per channel state. */
    fun process(x: Double, ch: Int): Double {
        val y = b0 * x + z1[ch]
        z1[ch] = b1 * x - a1 * y + z2[ch]
        z2[ch] = b2 * x - a2 * y
        return y
    }
}

/** EQ + "small transistor radio" colouring. Works on interleaved float frames in -1..1. */
class DspChain {
    private var fs = 44100.0
    private var ver = -1
    private val eq = Array(7) { Biquad() }
    private val eqActive = BooleanArray(7)
    private val hp = Biquad(); private val hp2 = Biquad(); private val lp = Biquad(); private val lp2 = Biquad(); private val body = Biquad()
    private var pre = 1.0
    private var transistor = true

    fun configure(sampleRate: Int) {
        fs = sampleRate.toDouble(); ver = -1
        eq.forEach { it.reset() }; hp.reset(); hp2.reset(); lp.reset(); lp2.reset(); body.reset()
    }

    private fun refresh() {
        if (ver == DspParams.version) return
        ver = DspParams.version
        val g = DspParams.eq
        for (i in 0 until 7) {
            eqActive[i] = abs(g[i]) > 0.05f
            val f = DspParams.bands[i].toDouble().coerceAtMost(fs * 0.45)
            eq[i].peaking(fs, f, 1.05, g[i].toDouble())
        }
        val maxBoost = g.maxOrNull()?.coerceAtLeast(0f) ?: 0f
        pre = 10.0.pow(-maxBoost * 0.6 / 20.0)
        transistor = DspParams.transistor
        hp.highpass(fs, 280.0, 0.75); hp2.highpass(fs, 220.0, 0.6)
        lp.lowpass(fs, 3600.0, 0.9); lp2.lowpass(fs, 4800.0, 0.6)
        body.peaking(fs, 1250.0, 1.3, 4.5)
    }

    fun process(buf: FloatArray, frames: Int, channels: Int) {
        refresh()
        var idx = 0
        for (n in 0 until frames) {
            if (transistor) {
                // mono speaker
                var m = 0.0
                for (c in 0 until channels) m += buf[idx + c]
                m /= channels
                var x = m * pre
                for (i in 0 until 7) if (eqActive[i]) x = eq[i].process(x, 0)
                x = hp.process(x, 0); x = hp2.process(x, 0)
                x = body.process(x, 0)
                x = lp.process(x, 0); x = lp2.process(x, 0)
                // gentle output-stage saturation
                x = tanh(x * 1.9) / tanh(1.9) * 0.9
                val y = x.toFloat()
                for (c in 0 until channels) buf[idx + c] = y
            } else {
                for (c in 0 until channels) {
                    var x = buf[idx + c].toDouble() * pre
                    for (i in 0 until 7) if (eqActive[i]) x = eq[i].process(x, c)
                    // soft limiter only above 0.9
                    if (abs(x) > 0.9) x = if (x > 0) 0.9 + 0.1 * tanh((x - 0.9) * 10) else -0.9 - 0.1 * tanh((-x - 0.9) * 10)
                    buf[idx + c] = x.toFloat()
                }
            }
            idx += channels
        }
    }
}

/** ExoPlayer audio processor running the DSP chain on decoded PCM. */
@OptIn(UnstableApi::class)
class RadioAudioProcessor : BaseAudioProcessor() {
    private val chain = DspChain()
    private var channels = 2
    private var tmp = FloatArray(0)

    override fun onConfigure(inputAudioFormat: AudioProcessor.AudioFormat): AudioProcessor.AudioFormat {
        if (inputAudioFormat.encoding != C.ENCODING_PCM_16BIT) throw AudioProcessor.UnhandledAudioFormatException(inputAudioFormat)
        channels = inputAudioFormat.channelCount
        chain.configure(inputAudioFormat.sampleRate)
        return inputAudioFormat
    }

    override fun queueInput(inputBuffer: ByteBuffer) {
        val bytes = inputBuffer.remaining()
        if (bytes == 0) return
        val samples = bytes / 2
        if (tmp.size < samples) tmp = FloatArray(samples)
        val ib = inputBuffer.order(ByteOrder.nativeOrder())
        for (i in 0 until samples) tmp[i] = ib.getShort().toFloat() / 32768f
        chain.process(tmp, samples / channels, channels)
        val out = replaceOutputBuffer(bytes)
        for (i in 0 until samples) {
            val v = (tmp[i] * 32767f).coerceIn(-32768f, 32767f)
            out.putShort(v.toInt().toShort())
        }
        out.flip()
    }

    override fun onFlush() { chain.configure(inputAudioFormat.sampleRate.takeIf { it > 0 } ?: 44100) }
}

/**
 * Generates the hiss, crackle and "between stations" swirl of a real FM receiver.
 * Level is set from the UI thread; the generator ramps smoothly to avoid zipper noise.
 */
class StaticEngine {
    @Volatile var level = 0f          // 0..1 target loudness
    @Volatile var detune = 1f         // 0 = on station, 1 = far away
    @Volatile private var running = false
    private var thread: Thread? = null
    private val sr = 44100
    private val chain = DspChain()

    fun start() {
        if (running) return
        running = true
        thread = Thread({ loop() }, "oldy-static").apply { priority = Thread.MAX_PRIORITY; start() }
    }

    fun stop() {
        running = false
        thread?.join(300)
        thread = null
    }

    private fun loop() {
        val minBuf = AudioTrack.getMinBufferSize(sr, AudioFormat.CHANNEL_OUT_MONO, AudioFormat.ENCODING_PCM_FLOAT)
        val track = AudioTrack.Builder()
            .setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA).setContentType(AudioAttributes.CONTENT_TYPE_MUSIC).build())
            .setAudioFormat(AudioFormat.Builder().setSampleRate(sr).setEncoding(AudioFormat.ENCODING_PCM_FLOAT).setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build())
            .setBufferSizeInBytes(max(minBuf, 4096 * 4))
            .setTransferMode(AudioTrack.MODE_STREAM)
            .build()
        chain.configure(sr)
        track.play()
        val n = 1024
        val buf = FloatArray(n)
        val rnd = Random(System.nanoTime())
        var cur = 0f
        // pink-ish noise state (Paul Kellet)
        var b0 = 0.0; var b1 = 0.0; var b2 = 0.0; var b3 = 0.0; var b4 = 0.0; var b5 = 0.0; var b6 = 0.0
        var swirlPhase = 0.0; var crackle = 0.0
        val tone = Biquad().apply { lowpass(sr.toDouble(), 7000.0, 0.7) }
        while (running) {
            val target = level
            val det = detune
            for (i in 0 until n) {
                cur += (target - cur) * 0.0015f
                val w = rnd.nextDouble() * 2 - 1
                b0 = 0.99886 * b0 + w * 0.0555179; b1 = 0.99332 * b1 + w * 0.0750759
                b2 = 0.96900 * b2 + w * 0.1538520; b3 = 0.86650 * b3 + w * 0.3104856
                b4 = 0.55000 * b4 + w * 0.5329522; b5 = -0.7616 * b5 - w * 0.0168980
                val pink = (b0 + b1 + b2 + b3 + b4 + b5 + b6 + w * 0.5362) * 0.11
                b6 = w * 0.115926
                val white = w * 0.55
                // near a station: swirling, gated hiss (FM capture effect)
                swirlPhase += 2 * PI * (3.0 + 9.0 * det) / sr
                val swirl = 1.0 - (1 - det) * 0.6 * (0.5 + 0.5 * sin(swirlPhase))
                if (rnd.nextDouble() < 0.0004 * (0.3 + det)) crackle = 1.0
                crackle *= 0.985
                val pop = if (crackle > 0.02) (rnd.nextDouble() * 2 - 1) * crackle * 0.9 else 0.0
                var s = (white * 0.55 + pink * 0.6) * swirl + pop
                s = tone.process(s, 0)
                buf[i] = (s * cur).toFloat()
            }
            chain.process(buf, n, 1)
            track.write(buf, 0, n, AudioTrack.WRITE_BLOCKING)
        }
        track.pause(); track.flush(); track.release()
    }
}

/** Slow multipath fading + dropouts for the "poor signal" switch. Returns 0..1 quality. */
class SignalWeather {
    private var t = 0.0
    private var depth = 0.0
    private var dropTimer = 0.0
    private val rnd = Random(42)
    private var a = rnd.nextDouble() * 6; private var b = rnd.nextDouble() * 6
    fun step(dt: Double): Float {
        t += dt
        val slow = 0.5 + 0.5 * sin(t * 0.7 + a) * sin(t * 0.23 + b)
        val fast = 0.5 + 0.5 * sin(t * 5.3 + a * 2)
        depth += (rnd.nextDouble() - 0.5) * dt * 0.8
        depth = depth.coerceIn(0.0, 1.0)
        if (dropTimer <= 0 && rnd.nextDouble() < dt * 0.12) dropTimer = 0.12 + rnd.nextDouble() * 0.5
        var q = 0.55 + 0.45 * slow - 0.15 * fast * depth
        if (dropTimer > 0) { dropTimer -= dt; q *= 0.15 }
        return sqrt(q.coerceIn(0.0, 1.0)).toFloat()
    }
}

fun smoothstep(e0: Float, e1: Float, x: Float): Float {
    val t = ((x - e0) / (e1 - e0)).coerceIn(0f, 1f)
    return t * t * (3 - 2 * t)
}

@Suppress("unused")
private fun db(x: Double) = 20 * kotlin.math.log10(max(1e-9, x))
@Suppress("unused")
private fun ex(x: Double) = exp(x)
