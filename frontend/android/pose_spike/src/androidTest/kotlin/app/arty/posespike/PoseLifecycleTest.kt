package app.arty.posespike

import android.os.SystemClock
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import app.arty.pose.Probe
import app.arty.pose.SpikeError
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assume.assumeTrue
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File
import java.io.IOException
import java.util.concurrent.atomic.AtomicBoolean

/**
 * Every resource made for a clip is released exactly once whatever fails, the first failure is the
 * one reported, a run after a failure works, and pictures the pipeline cannot read are refused before
 * a decoder or a model is made. Failures are injected through [Probe] around the real calls.
 */
@RunWith(AndroidJUnit4::class)
class PoseLifecycleTest {
    private val context = InstrumentationRegistry.getInstrumentation().context
    private val target = InstrumentationRegistry.getInstrumentation().targetContext
    private val converter = InstrumentationRegistry.getArguments().getString("converter") ?: "kotlin"
    private val results = File(target.getExternalFilesDir(null), "results/$converter").apply { mkdirs() }
    private val registry = JSONObject(context.assets.open("model_registry.json").reader().readText())
    private val videos = context.assets.list("").orEmpty().filter { it.endsWith(".mp4") || it.endsWith(".mov") }.sorted()

    /** Keeps every event; [fail] gives what the n-th occurrence of an event throws, if anything. */
    private class Recorder(private val fail: (String, Int) -> Throwable? = { _, _ -> null }) : Probe {
        val events = ArrayList<String>()

        override fun at(event: String) {
            events.add(event)
            fail(event, count(event))?.let { throw it }
        }

        fun count(event: String) = events.count { it == event }
    }

    private fun copy(name: String): File {
        val file = File(target.cacheDir, name)
        context.assets.open(name).use { input -> file.outputStream().use { input.copyTo(it) } }
        return file
    }

    /** A short clip with real movement. */
    private fun clip(): File {
        val good = videos.filterNot { name -> listOf("bad_", "limit_", "matrix_").any(name::startsWith) }
        assumeTrue("no videos were packed (-Party.spikeFixtures)", good.isNotEmpty())
        return copy(good.firstOrNull { it.contains("_vfr") } ?: good.first())
    }

    private fun run(
        video: File,
        probe: Probe,
        cancelled: AtomicBoolean = AtomicBoolean(false),
        timeoutMs: Long = 600_000,
        onStage: (String) -> Unit = {},
    ): String = try {
        PoseExtractor(context, registry, converter, probe)
            .extract(video, "lite", "lifecycle", cancelled, timeoutMs, onStage)
        "accepted"
    } catch (error: SpikeError) {
        error.code
    }

    private fun assertReleased(probe: Recorder, case: String) {
        for ((made, freed) in PAIRS) assertEquals("$case: $made/$freed", probe.count(made), probe.count(freed))
    }

    @Test
    fun aFailedStepReportsItsCodeReleasesEverythingAndTheNextRunWorks() {
        val video = clip()
        val failures = listOf(
            Failure("extractor.open", 1, IOException("injected"), "not_a_video"),
            Failure("codec.create", 1, RuntimeException("injected"), "decode_unsupported"),
            Failure("codec.configure", 1, IllegalStateException("injected"), "decode_unsupported"),
            Failure("codec.start", 1, IllegalStateException("injected"), "decode_unsupported"),
            Failure("image.get", 5, IllegalStateException("injected"), "decode_failed"),
            Failure("convert", 5, IllegalArgumentException("injected"), "convert_failed"),
            Failure("model.create", 1, RuntimeException("injected"), "model_load_failed"),
            Failure("detect", 10, RuntimeException("injected"), "inference_failed"),
        )
        val outcomes = JSONObject()
        for (failure in failures) {
            val probe = Recorder { name, n -> failure.thrown.takeIf { name == failure.event && n == failure.nth } }
            assertEquals(failure.event, failure.code, run(video, probe))
            assertReleased(probe, failure.event)
            val clean = Recorder()
            assertEquals("after ${failure.event}", "accepted", run(video, clean))
            assertReleased(clean, "after ${failure.event}")
            outcomes.put(failure.event, failure.code)
        }
        File(results, "lifecycle_failures.json").writeText(outcomes.toString())
    }

    @Test
    fun aCleanupThatFailsNeitherHidesTheResultNorTheFirstError() {
        val video = clip()
        for (event in TEARDOWN) {
            val probe = Recorder { name, _ -> IllegalStateException("injected").takeIf { name == event } }
            assertEquals(event, "accepted", run(video, probe))
            assertReleased(probe, event)
        }
        val all = Recorder { name, n ->
            when {
                name == "detect" && n == 10 -> RuntimeException("injected")
                name in TEARDOWN -> IllegalStateException("injected")
                else -> null
            }
        }
        assertEquals("inference_failed", run(video, all))
        assertReleased(all, "every cleanup fails after an inference error")
        assertEquals("accepted", run(video, Recorder()))
    }

    @Test
    fun cancellingAtEveryStageReleasesEverything() {
        val video = clip()
        for (stage in listOf("open", "model_init", "model_ready", "inference", "inferred", "publish")) {
            val cancelled = AtomicBoolean(false)
            val probe = Recorder()
            assertEquals(stage, "cancelled", run(video, probe, cancelled) { if (it == stage) cancelled.set(true) })
            assertReleased(probe, stage)
        }
    }

    /** A result that is ready only after the deadline is not returned (P13-04). */
    @Test
    fun aRunPastItsDeadlineIsATimeoutEvenAfterTheLastFrame() {
        val video = clip()
        val counted = Recorder()
        assertEquals("accepted", run(video, counted))
        for ((stage, nth) in listOf("inferred" to counted.count("detect"), "publish" to 1)) {
            val limit = 20_000L
            val start = SystemClock.elapsedRealtime()
            var seen = 0
            val probe = Recorder()
            val actual = run(video, probe, timeoutMs = limit) {
                if (it == stage && ++seen == nth) SystemClock.sleep(start + limit + 500 - SystemClock.elapsedRealtime())
            }
            assertEquals(stage, "timeout", actual)
            assertReleased(probe, "timeout at $stage")
        }
    }

    @Test
    fun picturesThePipelineCannotReadAreRefusedBeforeADecoderOrModelIsMade() {
        val refused = listOf("decode_unsupported", "unsupported_pixel_format", "unsupported_pixel_aspect")
        val cases = videos.filter { name -> refused.any { name.startsWith("bad_${it}__") } }
        assumeTrue("no such inputs packed", cases.isNotEmpty())
        val outcomes = JSONObject()
        for (name in cases) {
            val probe = Recorder()
            val file = copy(name)
            assertEquals(name, name.removePrefix("bad_").substringBefore("__"), run(file, probe))
            assertEquals("$name: no decoder", 0, probe.count("codec.create"))
            assertEquals("$name: no model", 0, probe.count("model.create"))
            assertReleased(probe, name)
            outcomes.put(name, "refused before decoder and model")
            file.delete()
        }
        File(results, "lifecycle_early_refusals.json").writeText(outcomes.toString())
    }

    @Test
    fun aSizeChangeMidStreamReleasesEverything() {
        val name = videos.firstOrNull { it.startsWith("bad_unsupported_size_change__") }
        assumeTrue("no size change input packed", name != null)
        val probe = Recorder()
        assertEquals("unsupported_size_change", run(copy(name!!), probe))
        assertReleased(probe, name)
    }

    private class Failure(val event: String, val nth: Int, val thrown: Throwable, val code: String)

    private companion object {
        val PAIRS = listOf(
            "extractor.created" to "extractor.released",
            "codec.created" to "codec.released",
            "model.created" to "model.released",
            "image.acquired" to "image.closed",
            "output.dequeued" to "output.released",
        )
        val TEARDOWN = listOf(
            "codec.stopped", "codec.released", "extractor.released", "model.released", "image.closed",
            "output.released",
        )
    }
}
