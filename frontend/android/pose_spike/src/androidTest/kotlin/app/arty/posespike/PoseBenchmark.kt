package app.arty.posespike

import android.os.Debug
import android.os.SystemClock
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import app.arty.pose.SpikeError
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assume.assumeTrue
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File
import java.security.MessageDigest
import java.util.concurrent.atomic.AtomicBoolean

/** Lowercase hex SHA-256 of [bytes]. */
internal fun sha256(bytes: ByteArray): String =
    MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }

/** Lowercase hex SHA-256 of a file of any size. */
internal fun sha256(file: File): String {
    val digest = MessageDigest.getInstance("SHA-256")
    file.inputStream().use { input ->
        val buffer = ByteArray(1 shl 16)
        while (true) {
            val count = input.read(buffer)
            if (count < 0) break
            digest.update(buffer, 0, count)
        }
    }
    return digest.digest().joinToString("") { "%02x".format(it) }
}

/**
 * Writes the pose [text] to [file] and returns what bench.json says of it: the name, the checksum of
 * exactly these bytes and the frame count (plan/2 of scripts/spike_bench.py).
 */
internal fun writePose(file: File, text: String, frames: Int): JSONObject {
    val bytes = text.toByteArray(Charsets.UTF_8)
    file.writeBytes(bytes)
    return JSONObject().put("file", file.name).put("sha256", sha256(bytes)).put("frames", frames)
}

/**
 * Timed runs for scripts/spike_bench.py; skipped unless `-e bench true`. One process measures one
 * converter: first a discarded cold run per model, then each clip once per model, then pairs of
 * clips one after the other. The script starts several processes and alternates the converters.
 */
@RunWith(AndroidJUnit4::class)
class PoseBenchmark {
    private val arguments = InstrumentationRegistry.getArguments()
    private val context = InstrumentationRegistry.getInstrumentation().context
    private val target = InstrumentationRegistry.getInstrumentation().targetContext
    private val converter = arguments.getString("converter") ?: "kotlin"
    private val registry = JSONObject(context.assets.open("model_registry.json").reader().readText())
    private val extractor = PoseExtractor(context, registry, converter)
    private val results = File(target.getExternalFilesDir(null), "results/bench").apply { mkdirs() }

    private fun list(name: String, default: String) =
        (arguments.getString(name) ?: default).split(',').filter { it.isNotEmpty() }

    private val models = list("models", "lite,full")

    /** Checksum of each copied clip, so that a result names the bytes it was measured on. */
    private val checksums = HashMap<String, String>()

    private fun copy(name: String): File {
        val file = File(target.cacheDir, name)
        context.assets.open(name).use { input -> file.outputStream().use { input.copyTo(it) } }
        checksums[name] = sha256(file)
        return file
    }

    private fun now() = SystemClock.elapsedRealtimeNanos() / 1e6

    /** One extraction: its timings and outcome, and the pose sequence when [keep] names a file. */
    private fun run(file: File, variant: String, kind: String, keep: String? = null): JSONObject {
        Runtime.getRuntime().gc() // the previous run's garbage is not this run's
        val entry = JSONObject().put("clip", file.name).put("model", variant).put("kind", kind)
            .put("sha256", checksums[file.name] ?: JSONObject.NULL)
        val started = now()
        try {
            val (sequence, timings) = extractor.extract(file, variant, file.name.substringBeforeLast('.'))
            val serializing = now()
            val text = sequence.toString()
            timings.serializeMs += now() - serializing
            entry.put("wall_ms", Math.round((now() - started) * 100) / 100.0)
                .put("outcome", "ok")
                .put("timings", timings.toJson())
                .put("coverage", sequence.getJSONObject("coverage"))
            keep?.let {
                entry.put("pose", writePose(File(results, it), text, sequence.getJSONArray("frames").length()))
            }
        } catch (error: SpikeError) {
            entry.put("outcome", error.code).put("wall_ms", Math.round((now() - started) * 100) / 100.0)
        }
        return entry
    }

    @Test
    fun measure() {
        assumeTrue("not a benchmark run", arguments.getString("bench") == "true")
        val clips = list("clips", "real_punt.mp4")
        val pairs = list("pairs", "").map { it.split('+') }
        val runs = JSONArray()
        // The host's plan (scripts/spike_bench.py) checks that the report is its own.
        val report = JSONObject().put("converter", converter)
            .put("session", arguments.getString("session") ?: JSONObject.NULL)
            .put("round", arguments.getString("round")?.toIntOrNull() ?: JSONObject.NULL)
            .put("models", JSONArray(models))
            .put("clips", JSONArray(clips))
            .put("runs", runs)
        val files = (clips + pairs.flatten()).distinct().associateWith(::copy)
        for (variant in models) runs.put(run(files.getValue(clips.first()), variant, "cold"))
        for (name in clips) {
            for (variant in models) {
                runs.put(run(files.getValue(name), variant, "single", "${variant}__${name.substringBeforeLast('.')}.json"))
            }
        }
        for (variant in models) {
            for ((first, second) in pairs.map { it[0] to it[1] }) {
                val started = now()
                val one = run(files.getValue(first), variant, "pair-first")
                val two = run(files.getValue(second), variant, "pair-second")
                val pair = JSONObject().put("kind", "pair").put("model", variant).put("clip", "$first+$second")
                    .put("wall_ms", Math.round((now() - started) * 100) / 100.0)
                    .put("outcome", if (one.getString("outcome") == "ok" && two.getString("outcome") == "ok") "ok" else "failed")
                runs.put(one).put(two).put(pair)
            }
        }
        files.values.forEach { it.delete() }
        File(results, "bench.json").writeText(report.toString())
    }

    /**
     * Memory and lifecycle over opened, repeated, alternated, cancelled and timed-out runs in one
     * process. The memory after every run is written down; judging a trend is the reader's work.
     */
    @Test
    fun stability() {
        assumeTrue("not a stability run", arguments.getString("stability") == "true")
        val files = list("clips", "real_punt.mp4").map(::copy)
        val file = files.first()
        val runs = JSONArray()
        val memory = JSONArray()
        fun note(step: String) = memory.put(memoryNow().put("step", step))
        fun refused(step: String, expected: String, block: () -> Unit) {
            val code = try {
                block()
                "accepted"
            } catch (error: SpikeError) {
                error.code
            }
            assertEquals(step, expected, code)
            note(step)
        }
        note("start")
        repeat(20) { i ->
            val stop = AtomicBoolean(false)
            refused("open-close", "cancelled") {
                extractor.extract(file, models[i % models.size], "open", stop, onStage = { if (it == "model_ready") stop.set(true) })
            }
        }
        repeat(10) { i ->
            runs.put(run(file, models[i % models.size], "repeat"))
            note("repeat")
        }
        if (files.size > 1) {
            repeat(5) { i ->
                for (next in files) runs.put(run(next, models[i % models.size], "alternate"))
                note("alternate")
            }
        }
        repeat(20) { i ->
            val stop = AtomicBoolean(false)
            refused("cancel", "cancelled") {
                extractor.extract(file, models[i % models.size], "cancel", stop, onFrame = { if (it == i) stop.set(true) })
            }
        }
        repeat(5) { refused("timeout", "timeout") { extractor.extract(file, "lite", "slow", timeoutMs = 1) } }
        repeat(10) { i ->
            runs.put(run(file, models[i % models.size], "after-abort"))
            note("after-abort")
        }
        files.forEach { it.delete() }
        // Written before judging, so that a failed run can be read.
        File(results, "stability.json").writeText(
            JSONObject().put("converter", converter).put("open_closes", 20).put("cancels", 20).put("timeouts", 5)
                .put("memory", memory).put("runs", runs).toString(),
        )
        for (i in 0 until runs.length()) assertEquals("run $i", "ok", runs.getJSONObject(i).getString("outcome"))
    }
}

/** This process's memory after a garbage collection, in kB. */
internal fun memoryNow(): JSONObject {
    Runtime.getRuntime().gc()
    val info = Debug.MemoryInfo().also { Debug.getMemoryInfo(it) }
    fun stat(name: String) = info.getMemoryStat(name)?.toLongOrNull() ?: JSONObject.NULL
    return JSONObject().put("pss_kb", info.totalPss)
        .put("java_heap_kb", stat("summary.java-heap"))
        .put("native_heap_kb", stat("summary.native-heap"))
        .put("graphics_kb", stat("summary.graphics"))
}
