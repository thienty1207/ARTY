package app.arty.posespike

import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File
import java.util.concurrent.atomic.AtomicBoolean

/**
 * Runs the native extraction on the videos packed into this test APK. Files named
 * `bad_<code>__name.ext` must be refused with that code. Results go to files/results for adb.
 */
@RunWith(AndroidJUnit4::class)
class PoseSpikeTest {
    private val context = InstrumentationRegistry.getInstrumentation().context
    private val target = InstrumentationRegistry.getInstrumentation().targetContext
    private val results = File(target.filesDir, "results").apply { mkdirs() }
    private val registry = JSONObject(context.assets.open("model_registry.json").reader().readText())
    private val extractor = PoseExtractor(context, registry)
    private val videos = context.assets.list("").orEmpty().filter { it.endsWith(".mp4") || it.endsWith(".mov") }.sorted()

    private fun copy(name: String): File {
        val file = File(target.cacheDir, name)
        context.assets.open(name).use { input -> file.outputStream().use { input.copyTo(it) } }
        return file
    }

    private fun code(block: () -> Unit): String = try {
        block()
        "accepted"
    } catch (error: SpikeError) {
        error.code
    }

    @Test
    fun extractsEveryVideoWithBothModels() {
        val good = videos.filterNot { it.startsWith("bad_") }
        assumeTrue("no videos were packed (-Party.spikeFixtures)", good.isNotEmpty())
        for (variant in listOf("lite", "full")) {
            for (name in good) {
                val file = copy(name)
                val stem = name.substringBeforeLast('.')
                val (sequence, timings) = extractor.extract(file, variant, stem)
                File(results, "${variant}__$stem.json").writeText(sequence.toString())
                File(results, "${variant}__$stem.timings.json").writeText(timings.toJson().toString())
                assertTrue(name, sequence.getJSONArray("frames").length() > 0)
                file.delete()
            }
        }
    }

    @Test
    fun badInputsGetStableCodes() {
        val bad = videos.filter { it.startsWith("bad_") }
        assumeTrue("no bad inputs packed", bad.isNotEmpty())
        val outcomes = JSONObject()
        for (name in bad) {
            val file = copy(name)
            val expected = name.removePrefix("bad_").substringBefore("__")
            val actual = code { extractor.extract(file, "lite", "bad") }
            outcomes.put(name, actual)
            file.delete()
            assertEquals(name, expected, actual)
        }
        File(results, "bad_inputs.json").writeText(outcomes.toString())
    }

    @Test
    fun cancellationTimeoutAndUnknownModelReleaseEverything() {
        val name = videos.firstOrNull { it.startsWith("vfr") } ?: videos.first { !it.startsWith("bad_") }
        val file = copy(name)
        val cancelled = AtomicBoolean(false)
        var last = -1
        assertEquals(
            "cancelled",
            code {
                extractor.extract(file, "lite", "cancel", cancelled, onFrame = {
                    last = it
                    if (it == 5) cancelled.set(true)
                })
            },
        )
        assertEquals("no frame may follow a cancellation", 5, last)
        assertEquals("timeout", code { extractor.extract(file, "lite", "slow", timeoutMs = 1) })
        assertEquals("model_unknown", code { extractor.extract(file, "heavy", "none") })
        // Decoders are a limited resource: a run after many aborted ones still works.
        repeat(8) {
            val stop = AtomicBoolean(false)
            code { extractor.extract(file, "lite", "again", stop, onFrame = { stop.set(true) }) }
        }
        val (sequence, _) = extractor.extract(file, "lite", "after")
        assertTrue(sequence.getJSONArray("frames").length() > 5)
        File(results, "lifecycle.txt").writeText("cancel@5 ok, timeout ok, unknown model ok, 8 aborts then run ok")
        file.delete()
    }
}
