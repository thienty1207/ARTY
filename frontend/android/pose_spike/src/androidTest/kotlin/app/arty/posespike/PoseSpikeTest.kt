package app.arty.posespike

import android.media.MediaExtractor
import android.media.MediaFormat
import android.media.MediaMetadataRetriever
import android.os.SystemClock
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import app.arty.pose.SpikeError
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File
import java.io.RandomAccessFile
import java.security.MessageDigest
import java.util.concurrent.atomic.AtomicBoolean

/**
 * Runs the native extraction on the videos packed into this test APK. Files named
 * `bad_<code>__name.ext` must be refused with that code; `limit_<ok|code>__name.mp4` are the
 * ADR-023 boundary clips and `matrix_<answer>__name.mp4` the colour inputs of
 * backend/tests/support/device_clips.py. `-e converter libyuv` runs the
 * same checks with libyuv. Results go to the app's external files/results/<converter> for adb.
 */
@RunWith(AndroidJUnit4::class)
class PoseSpikeTest {
    private val context = InstrumentationRegistry.getInstrumentation().context
    private val target = InstrumentationRegistry.getInstrumentation().targetContext
    private val converter = InstrumentationRegistry.getArguments().getString("converter") ?: "kotlin"
    private val results = File(target.getExternalFilesDir(null), "results/$converter").apply { mkdirs() }
    private val registry = JSONObject(context.assets.open("model_registry.json").reader().readText())
    private val extractor = PoseExtractor(context, registry, converter)
    private val videos = context.assets.list("").orEmpty().filter { it.endsWith(".mp4") || it.endsWith(".mov") }.sorted()
    private val good = videos.filterNot { name -> listOf("bad_", "limit_", "matrix_").any(name::startsWith) }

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

    /** A clip long enough to cancel in the middle of. */
    private fun cancellable(): String {
        assumeTrue("no videos were packed (-Party.spikeFixtures)", good.isNotEmpty())
        return good.firstOrNull { it.startsWith("vfr") || it.contains("_vfr") } ?: good.first()
    }

    @Test
    fun extractsEveryVideoWithBothModels() {
        assumeTrue("no videos were packed (-Party.spikeFixtures)", good.isNotEmpty())
        for (variant in listOf("lite", "full")) {
            for (name in good) {
                val file = copy(name)
                val stem = name.substringBeforeLast('.')
                val (sequence, timings) = extractor.extract(file, variant, stem)
                val started = SystemClock.elapsedRealtimeNanos()
                val text = sequence.toString()
                timings.serializeMs += (SystemClock.elapsedRealtimeNanos() - started) / 1e6
                File(results, "${variant}__$stem.json").writeText(text)
                File(results, "${variant}__$stem.timings.json").writeText(timings.toJson().toString())
                assertTrue(name, sequence.getJSONArray("frames").length() > 0)
                // A silent fallback to Kotlin must not pass as a libyuv result.
                assertEquals(name, converter, timings.converterUsed)
                assertEquals(name, 0, timings.fallbackFrames)
                file.delete()
            }
        }
    }

    /** plan/2: bench.json vouches for the exact bytes of a pose file. The digest is the known one of "abc". */
    @Test
    fun aPoseLinkNamesTheBytesOnDisk() {
        val file = File(target.cacheDir, "lite__link.json")
        val link = writePose(file, "abc", 7)
        assertEquals("abc", file.readText())
        assertEquals("lite__link.json", link.getString("file"))
        assertEquals("ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad", link.getString("sha256"))
        assertEquals(7, link.getInt("frames"))
        assertEquals(link.getString("sha256"), sha256(file))
        file.delete()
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

    /** The answer in the name: the matrix that the decoded samples, all (120, 90, 200), need. */
    @Test
    fun colourTagsDecideTheMatrix() {
        val inputs = videos.filter { it.startsWith("matrix_") }
        assumeTrue("no colour inputs were packed", inputs.isNotEmpty())
        val got = JSONObject()
        val expected = JSONObject()
        for (name in inputs) {
            val seen = sortedSetOf<String>()
            var frames = 0
            val outcome = code {
                extractor.forEachFrame(copy(name)) { planes, matrix, _ ->
                    val chroma = planes.height / 4 * planes.uvRowStride + planes.width / 4 * planes.uvPixelStride
                    val samples = listOf(
                        planes.y.get(planes.height / 2 * planes.yRowStride + planes.width / 2),
                        planes.u.get(chroma),
                        planes.v.get(chroma),
                    ).map { it.toInt() and 0xff }
                    // The decoder must hand out the stored samples, not converted ones.
                    val exact = samples.zip(listOf(120, 90, 200)).all { (got, stored) -> got in stored - 1..stored + 1 }
                    seen.add(if (exact) matrix.name else "samples $samples")
                    frames++
                }
            }
            if (outcome == "accepted" && frames != 12) seen.add("$frames frames")
            got.put(name, if (outcome == "accepted") seen.joinToString() else outcome)
            expected.put(name, name.removePrefix("matrix_").substringBefore("__"))
        }
        File(results, "colours.json").writeText(got.toString(1))
        assertEquals(expected.toString(1), got.toString(1))
    }

    /** ADR-023: 60 000 ms is inclusive, with no slack; the same files as the Python reference. */
    @Test
    fun durationLimitIsInclusive() {
        val limits = videos.filter { it.startsWith("limit_") }
        assumeTrue("no limit clips packed", limits.isNotEmpty())
        val outcomes = JSONObject()
        val wrong = ArrayList<String>()
        for (name in limits) {
            val file = copy(name)
            val expected = name.removePrefix("limit_").substringBefore("__").let { if (it == "ok") "accepted" else it }
            val actual = code { extractor.extract(file, "lite", "limit") }
            outcomes.put(name, actual)
            if (actual != expected) wrong.add("$name: $actual")
            file.delete()
        }
        File(results, "limits.json").writeText(outcomes.toString())
        assertEquals(emptyList<String>(), wrong)
    }

    /** ADR-023: 100 000 000 bytes is inclusive; the padding box is skipped by the demuxer. */
    @Test
    fun sizeLimitCountsEveryByte() {
        val name = videos.firstOrNull { it.startsWith("limit_ok__") } ?: cancellable()
        val source = copy(name)
        val outcomes = JSONObject()
        for ((size, expected) in listOf(
            99_999_999L to "accepted",
            100_000_000L to "accepted",
            100_000_001L to "file_too_large",
        )) {
            val file = padded(source, size)
            assertEquals(size, file.length())
            val actual = code { extractor.extract(file, "lite", "size") }
            outcomes.put(size.toString(), actual)
            file.delete()
            assertEquals("$size bytes", expected, actual)
        }
        File(results, "sizes.json").writeText(outcomes.toString())
        source.delete()
    }

    /** A copy of `source` exactly `size` bytes long, by a trailing `free` box. */
    private fun padded(source: File, size: Long): File {
        val file = File(target.cacheDir, "padded.mp4")
        source.copyTo(file, overwrite = true)
        val extra = size - file.length()
        RandomAccessFile(file, "rw").use {
            it.seek(it.length())
            it.writeInt(extra.toInt())
            it.write("free".toByteArray(Charsets.US_ASCII))
            it.setLength(size)
        }
        return file
    }

    @Test
    fun cancellationStopsAtEveryStage() {
        val file = copy(cancellable())
        val report = JSONObject()
        for (stage in listOf("open", "model_init", "model_ready", "inference", "inferred", "publish")) {
            val cancelled = AtomicBoolean(false)
            val seen = ArrayList<String>()
            val actual = code {
                extractor.extract(file, "lite", "cancel", cancelled, onStage = {
                    seen.add(it)
                    if (it == stage) cancelled.set(true)
                })
            }
            assertEquals(stage, "cancelled", actual)
            assertEquals("nothing may run after a cancellation at $stage", stage, seen.last())
            report.put(stage, "cancelled after ${seen.size} stage(s)")
        }
        // Cancelled before it starts: nothing is opened.
        val seen = ArrayList<String>()
        assertEquals("cancelled", code {
            extractor.extract(file, "lite", "early", AtomicBoolean(true), onStage = { seen.add(it) })
        })
        assertEquals(listOf("open"), seen)
        val (sequence, _) = extractor.extract(file, "lite", "after")
        assertTrue(sequence.getJSONArray("frames").length() > 5)
        File(results, "cancel_stages.json").writeText(report.toString())
        file.delete()
    }

    @Test
    fun cancellationTimeoutAndUnknownModelReleaseEverything() {
        val file = copy(cancellable())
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

    /** The decoder is already running when a model fails; every failure must release it. */
    @Test
    fun brokenModelsFailWithStableCodesAndReleaseEverything() {
        val file = copy(cancellable())
        val registryBytes = context.assets.open("model_registry.json").use { it.readBytes() }
        fun broken(change: (JSONObject) -> Unit): PoseExtractor {
            val copy = JSONObject(String(registryBytes, Charsets.UTF_8))
            val models = copy.getJSONArray("models")
            (0 until models.length()).map(models::getJSONObject)
                .filter { it.getString("variant") == "lite" }
                .forEach(change)
            return PoseExtractor(context, copy, converter)
        }
        val cases = listOf(
            "model_checksum_mismatch" to broken { it.put("sha256", "0".repeat(64)) },
            "model_size_mismatch" to broken { it.put("size_bytes", 1) },
            "model_missing" to broken { it.put("file_name", "absent.task") },
            // The registry itself, correctly checksummed, is not a model MediaPipe can load.
            "model_load_failed" to broken {
                it.put("file_name", "model_registry.json")
                    .put("size_bytes", registryBytes.size)
                    .put("sha256", sha256(registryBytes))
            },
        )
        val outcomes = JSONObject()
        for ((expected, subject) in cases) {
            repeat(4) { assertEquals(expected, code { subject.extract(file, "lite", "broken") }) }
            outcomes.put(expected, "4 times")
        }
        val (sequence, _) = extractor.extract(file, "lite", "after")
        assertTrue(sequence.getJSONArray("frames").length() > 5)
        File(results, "broken_models.json").writeText(outcomes.toString())
        file.delete()
    }

    /**
     * What Android reads from each file, the facts the S002 probe writes into a manifest. Compared
     * on the host with PyAV to check the file-matching tolerance of the Python reference.
     */
    @Test
    fun recordsWhatAndroidReadsFromEveryFile() {
        assumeTrue("no videos were packed (-Party.spikeFixtures)", videos.isNotEmpty())
        val facts = JSONObject()
        for (name in videos) {
            val file = copy(name)
            facts.put(name, androidFacts(file))
            file.delete()
        }
        File(results, "facts.json").writeText(facts.toString())
    }

    private fun androidFacts(file: File): JSONObject {
        val facts = JSONObject().put("size_bytes", file.length())
        val extractor = MediaExtractor()
        try {
            extractor.setDataSource(file.path)
            (0 until extractor.trackCount)
                .firstOrNull { extractor.getTrackFormat(it).getString(MediaFormat.KEY_MIME)?.startsWith("video/") == true }
                ?.let { track ->
                    extractor.selectTrack(track)
                    facts.put("first_sample_time_us", extractor.sampleTime)
                    val format = extractor.getTrackFormat(track)
                    facts.put("video_mime", format.getString(MediaFormat.KEY_MIME))
                    if (format.containsKey(MediaFormat.KEY_DURATION)) {
                        facts.put("track_duration_us", format.getLong(MediaFormat.KEY_DURATION))
                    }
                    facts.put("width", format.getInteger(MediaFormat.KEY_WIDTH))
                    facts.put("height", format.getInteger(MediaFormat.KEY_HEIGHT))
                    for (key in listOf("sar-width", "sar-height", "color-standard", "color-range")) {
                        if (format.containsKey(key)) facts.put(key, format.getInteger(key))
                    }
                    format.getByteBuffer("csd-0")?.let { csd -> // the parameter sets the decoder gets
                        val head = ByteArray(minOf(csd.remaining(), 64)).also { csd.duplicate().get(it) }
                        facts.put("csd0_hex", head.joinToString("") { "%02x".format(it) })
                    }
                }
        } catch (error: Exception) {
            facts.put("extractor_error", error.javaClass.simpleName)
        } finally {
            extractor.release()
        }
        val retriever = MediaMetadataRetriever()
        try {
            retriever.setDataSource(file.path)
            for ((key, id) in listOf(
                "container_duration_ms" to MediaMetadataRetriever.METADATA_KEY_DURATION,
                "rotation_degrees" to MediaMetadataRetriever.METADATA_KEY_VIDEO_ROTATION,
                "frame_count" to MediaMetadataRetriever.METADATA_KEY_VIDEO_FRAME_COUNT,
            )) {
                retriever.extractMetadata(id)?.let { facts.put(key, it.toLong()) }
            }
        } catch (error: RuntimeException) {
            facts.put("retriever_error", error.javaClass.simpleName)
        } finally {
            retriever.release()
        }
        return facts
    }
}
