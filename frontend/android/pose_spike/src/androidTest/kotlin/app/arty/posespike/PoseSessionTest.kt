package app.arty.posespike

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.media.MediaMetadataRetriever
import android.os.Debug
import android.system.Os
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import app.arty.pose.FlutterError
import app.arty.pose.FollowingStarted
import app.arty.pose.FrameConverter
import app.arty.pose.NextFrame
import app.arty.pose.OpenedClip
import app.arty.pose.PixelRegion
import app.arty.pose.PoseModels
import app.arty.pose.PoseSessionHost
import app.arty.pose.Probe
import app.arty.pose.SeenPoses
import app.arty.pose.ShownPicture
import app.arty.pose.SpikeError
import app.arty.pose.YuvPlanes
import app.arty.pose.sourceTimesUs
import com.google.mediapipe.framework.image.BitmapImageBuilder
import com.google.mediapipe.tasks.vision.core.RunningMode
import org.json.JSONObject
import org.junit.After
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File
import java.nio.ByteBuffer
import java.util.Collections
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/**
 * The session Dart drives (ADR-033), called on the main thread as Flutter calls it. The clips are
 * those of `-Party.spikeFixtures`, named as PoseSpikeTest says.
 */
@RunWith(AndroidJUnit4::class)
class PoseSessionTest {
    private val instrumentation = InstrumentationRegistry.getInstrumentation()
    private val context = instrumentation.context
    private val target = instrumentation.targetContext
    private val registry = JSONObject(context.assets.open("model_registry.json").reader().readText())
    private val videos = context.assets.list("").orEmpty()
        .filterNot { '.' !in it || it.endsWith(".task") || it.endsWith(".json") }.sorted()
    private val good = videos.filter { it.endsWith(".mp4") || it.endsWith(".mov") }
        .filterNot { name -> listOf("bad_", "limit_", "matrix_").any(name::startsWith) }

    /** Those with a person and of a few seconds; the 10-bit one is refused. */
    private val short = good.filterNot { name -> listOf("_loop_", "no_person", "hevc10").any { it in name } }
    private val hosts = ArrayList<PoseSessionHost>()

    /** Counts every event; [on] may throw, or hold the worker. */
    private class Recorder(private val on: (String, Int) -> Unit = { _, _ -> }) : Probe {
        private val events = Collections.synchronizedList(ArrayList<String>())

        override fun at(event: String) {
            events.add(event)
            on(event, count(event))
        }

        fun count(event: String) = synchronized(events) { events.count { it == event } }

        fun assertReleased(case: String) {
            for ((made, freed) in PAIRS) assertEquals("$case: $made/$freed", count(made), count(freed))
        }
    }

    /** Holds the worker at the [nth] of [event] until [release]. */
    private class Gate(private val event: String, private val nth: Int = 1) {
        private val reached = CountDownLatch(1)
        private val open = CountDownLatch(1)
        val probe = Recorder { name, n ->
            if (name == event && n == nth) {
                reached.countDown()
                open.await(60, TimeUnit.SECONDS)
            }
        }

        fun await() = assertTrue("$event was not reached", reached.await(60, TimeUnit.SECONDS))

        fun release() = open.countDown()
    }

    private class Answer<T> {
        private val given = CountDownLatch(1)
        private val answers = Collections.synchronizedList(ArrayList<Result<T>>())

        fun give(value: Result<T>) {
            answers.add(value)
            given.countDown()
        }

        fun await(): Result<T> {
            assertTrue("no answer", given.await(180, TimeUnit.SECONDS))
            return answers.single() // a second answer fails here
        }

        val isGiven get() = given.count == 0L
    }

    private fun host(probe: Probe = Probe {}, converter: String = "libyuv") =
        PoseSessionHost(context, converter, probe).also { hosts.add(it) }

    @After
    fun detachAll() = onMain { hosts.forEach { it.detach() } }

    private fun onMain(block: () -> Unit) = instrumentation.runOnMainSync(block)

    private fun <T> start(call: ((Result<T>) -> Unit) -> Unit): Answer<T> {
        val answer = Answer<T>()
        onMain { call(answer::give) }
        return answer
    }

    private fun PoseSessionHost.open(video: File, id: String = "a"): Result<OpenedClip> =
        start<OpenedClip> { open(id, video.path, it) }.await()

    private fun PoseSessionHost.show(index: Int, side: Long = 1080, id: String = "a"): Result<ShownPicture> =
        start<ShownPicture> { showFrame(id, index.toLong(), side, "lite", it) }.await()

    private fun PoseSessionHost.follow(id: String = "a"): Result<FollowingStarted> =
        start<FollowingStarted> { startFollowing(id, "lite", it) }.await()

    private fun PoseSessionHost.step(id: String = "a"): Result<NextFrame?> = start<NextFrame?> { next(id, it) }.await()

    private fun PoseSessionHost.see(vararg regions: PixelRegion, id: String = "a"): Result<List<SeenPoses>> =
        start<List<SeenPoses>> { look(id, regions.toList(), it) }.await()

    private fun PoseSessionHost.rgb(vararg xy: Int, id: String = "a"): Result<ByteArray> =
        start<ByteArray> { colours(id, xy, it) }.await()

    private fun PoseSessionHost.end(id: String = "a") = start<Unit> { close(id, it) }.await().getOrThrow()

    private fun <T> assertRefused(case: String, code: String, result: Result<T>, cause: String? = null) {
        val error = result.exceptionOrNull() as? FlutterError
        assertEquals(case, code, error?.code ?: "accepted")
        assertEquals("$case: cause", cause, error?.details)
        assertNull("$case: text", error?.message)
    }

    private fun copy(name: String): File {
        val file = File(target.cacheDir, name)
        context.assets.open(name).use { input -> file.outputStream().use { input.copyTo(it) } }
        return file
    }

    private fun made(name: String, bytes: ByteArray) = File(target.cacheDir, name).apply { writeBytes(bytes) }

    private fun clip(): File {
        assumeTrue("no videos were packed (-Party.spikeFixtures)", short.isNotEmpty())
        return copy(short.firstOrNull { it.contains("_vfr") } ?: short.first())
    }

    private fun OpenedClip.whole() = PixelRegion(0, 0, width, height)

    private fun assertSamePoses(case: String, expected: SeenPoses, actual: SeenPoses) {
        assertEquals("$case: poses", expected.poses.size, actual.poses.size)
        expected.poses.zip(actual.poses).forEach { (one, other) -> assertArrayEquals(case, one, other, 0.0) }
    }

    @Test
    fun aFrameAskedForTwiceIsTheSameAndIsTheOneTheFollowingMeets() {
        assumeTrue(short.isNotEmpty())
        var poses = 0
        for (name in short) {
            val host = host()
            val video = copy(name)
            val clip = host.open(video).getOrThrow()
            val last = clip.sourceTimesUs.size - 1
            val shown = listOf(last, 0, last / 2, 1).filter { it in 0..last }.distinct().associateWith { index ->
                val once = host.show(index).getOrThrow()
                val again = host.show(index).getOrThrow()
                assertEquals("$name $index: time", clip.sourceTimesUs[index], once.sourceTimeUs)
                assertEquals("$name $index: time again", once.sourceTimeUs, again.sourceTimeUs)
                assertSamePoses("$name $index: again", once.seen, again.seen)
                assertArrayEquals("$name $index: picture", once.jpeg, again.jpeg)
                once
            }
            host.follow().getOrThrow()
            for (index in 0..last) {
                val frame = host.step().getOrThrow()!!
                val expected = shown[index] ?: continue
                assertEquals("$name $index: followed", expected.sourceTimeUs, frame.sourceTimeUs)
                assertSamePoses("$name $index: followed", expected.seen, host.see(clip.whole()).getOrThrow().single())
                poses += expected.seen.poses.size
            }
            host.end()
        }
        assertTrue("no pose was compared", poses > 0)
    }

    @Test
    fun thePreviewFitsAndKeepsItsShape() {
        val host = host()
        val clip = host.open(clip()).getOrThrow()
        val longest = maxOf(clip.width, clip.height)
        for (side in listOf(longest / 2, longest, longest * 2)) {
            val shown = host.show(0, side).getOrThrow()
            val picture = BitmapFactory.decodeByteArray(shown.jpeg, 0, shown.jpeg.size)
            assertEquals(shown.width.toInt() to shown.height.toInt(), picture.width to picture.height)
            assertEquals(minOf(side, longest), maxOf(shown.width, shown.height))
            assertEquals(
                clip.width.toDouble() / clip.height, shown.width.toDouble() / shown.height,
                2.0 / minOf(shown.width, shown.height),
            )
        }
        assertRefused("side 0", "invalid_size", host.show(0, 0))
        assertRefused("before", "frame_unknown", host.show(-1))
        assertRefused("after", "frame_unknown", host.show(clip.sourceTimesUs.size))
    }

    @Test
    fun aWholeFollowingGivesTheExtractorsTimes() {
        assumeTrue(short.isNotEmpty())
        for (name in short) {
            val video = copy(name)
            val frames = PoseExtractor(context, registry, "libyuv").extract(video, "lite", name).first.getJSONArray("frames")
            val expected = (0 until frames.length()).map { frames.getJSONObject(it).getLong("source_pts_ms") }
            assertEquals(name, expected, followAll(name, video).map { Math.round(it / 1000.0) })
        }
    }

    @Test
    fun clipsAtTheLimitsAreFollowedToTheEnd() {
        val clips = videos.filter { it.startsWith("limit_ok__") }
        assumeTrue(clips.isNotEmpty())
        for (name in clips) followAll(name, copy(name))
        for (name in videos.filter { it.startsWith("limit_clip_too_long__") }) {
            assertRefused(name, "clip_too_long", host().open(copy(name)))
        }
    }

    /** The decoder's times, which must be the ones listed on opening. */
    private fun followAll(name: String, video: File): List<Long> {
        val host = host()
        val clip = host.open(video).getOrThrow()
        host.follow().getOrThrow()
        val times = ArrayList<Long>()
        while (true) {
            val frame = host.step().getOrThrow() ?: break
            assertEquals("$name: index", times.size.toLong(), frame.index)
            assertTrue("$name ${frame.index}: not as listed", frame.asListed)
            times.add(frame.sourceTimeUs)
        }
        assertEquals("$name: frames", clip.sourceTimesUs.toList(), times)
        assertRefused("$name: after the last", "not_following", host.step())
        host.end()
        return times
    }

    /** Against a crop, a model and a mapping made here, on every clip, turned ones included. */
    @Test
    fun aRegionIsSeenAsTheCroppedPictureWouldBe() {
        assumeTrue(short.isNotEmpty())
        val models = PoseModels(context, registry)
        val own = models.create(models.spec("lite"), RunningMode.IMAGE)
        var poses = 0
        var turned = 0
        try {
            for (name in short) {
                val host = host()
                val video = copy(name)
                val clip = host.open(video).getOrThrow()
                assertUpright(name, video, clip)
                if (clip.rotationDegrees != 0L) turned++
                host.follow().getOrThrow()
                val left = (clip.width / 10).toInt()
                val top = (clip.height / 20).toInt()
                val width = (clip.width * 8 / 10).toInt()
                val height = (clip.height * 9 / 10).toInt()
                val region = PixelRegion(left.toLong(), top.toLong(), width.toLong(), height.toLong())
                var converter: FrameConverter? = null
                var index = 0
                PoseExtractor(context, registry, "libyuv").forEachFrame(video) { planes, matrix, rotation ->
                    val used = converter
                        ?: FrameConverter.create("libyuv", planes.width, planes.height, rotation).also { converter = it }
                    val picture = used.upright(planes, matrix)
                    host.step().getOrThrow()!!
                    if (index++ % 10 == 0) {
                        val x = left + width / 3
                        val y = top + height / 3
                        val pixel = picture.getPixel(x, y)
                        assertArrayEquals(
                            "$name: colour",
                            byteArrayOf((pixel shr 16).toByte(), (pixel shr 8).toByte(), pixel.toByte()),
                            host.rgb(x, y).getOrThrow(),
                        )
                        val part = Bitmap.createBitmap(picture, left, top, width, height)
                        val expected = own.detect(BitmapImageBuilder(part).build()).landmarks()
                        val (seen, again) = host.see(region, region).getOrThrow()
                        assertSamePoses("$name: asked twice", seen, again)
                        assertEquals("$name: poses", expected.size, seen.poses.size)
                        expected.zip(seen.poses).forEach { (points, values) ->
                            assertEquals(33 * 5, values.size)
                            points.forEachIndexed { i, point ->
                                val x0 = (left + point.x().toDouble() * width) / clip.width
                                val y0 = (top + point.y().toDouble() * height) / clip.height
                                assertEquals("$name x $i", x0, values[i * 5], 1e-9)
                                assertEquals("$name y $i", y0, values[i * 5 + 1], 1e-9)
                                assertEquals("$name z $i", point.z().toDouble() * width / clip.width, values[i * 5 + 2], 1e-9)
                                assertEquals(point.visibility().get().toDouble(), values[i * 5 + 3], 0.0)
                                assertEquals(point.presence().get().toDouble(), values[i * 5 + 4], 0.0)
                            }
                            poses++
                        }
                        part.recycle()
                    }
                }
                converter?.close()
                host.end()
            }
        } finally {
            own.close()
        }
        assertTrue("no pose was compared", poses > 0)
        assertTrue("no turned clip was packed", turned > 0)
    }

    private fun assertUpright(name: String, video: File, clip: OpenedClip) {
        val retriever = MediaMetadataRetriever()
        try {
            retriever.setDataSource(video.path)
            fun fact(key: Int) = retriever.extractMetadata(key)!!.toLong()
            val stored = fact(MediaMetadataRetriever.METADATA_KEY_VIDEO_WIDTH) to
                fact(MediaMetadataRetriever.METADATA_KEY_VIDEO_HEIGHT)
            val rotation = fact(MediaMetadataRetriever.METADATA_KEY_VIDEO_ROTATION)
            assertEquals("$name: rotation", rotation, clip.rotationDegrees)
            val upright = if (rotation % 180 == 0L) stored else stored.second to stored.first
            assertEquals("$name: size", upright, clip.width to clip.height)
        } finally {
            retriever.release()
        }
    }

    /** Y 120, U 90, V 200 in BT.601 limited range is about (236, 77, 44), worked out by hand. */
    @Test
    fun coloursAreThoseOfThePictureAndPositionsStayInIt() {
        val name = videos.firstOrNull { it.startsWith("matrix_BT601_LIMITED__") }
        assumeTrue(name != null)
        val host = host()
        val clip = host.open(copy(name!!)).getOrThrow()
        host.follow().getOrThrow()
        assertRefused("nothing held yet", "no_frame", host.rgb(0, 0))
        host.follow().getOrThrow()
        host.step().getOrThrow()
        val rgb = host.rgb(5, 5, -100, -100, Int.MAX_VALUE, clip.height.toInt()).getOrThrow()
        assertEquals(9, rgb.size)
        for (i in 0 until 3) {
            for ((channel, value) in listOf(236, 77, 44).withIndex()) {
                assertEquals("point $i channel $channel", value.toDouble(), (rgb[3 * i + channel].toInt() and 0xff).toDouble(), 3.0)
            }
        }
        assertEquals(3200 * 3, host.rgb(*IntArray(6400)).getOrThrow().size)
        for (wrong in listOf(IntArray(3), IntArray(6402))) {
            assertRefused("${wrong.size} numbers", "invalid_positions", host.rgb(*wrong))
            assertRefused("an error ends it", "not_following", host.step())
            host.follow().getOrThrow()
            host.step().getOrThrow()
        }
    }

    @Test
    fun regionsOutsideThePictureAreRefused() {
        val host = host()
        val clip = host.open(clip()).getOrThrow()
        val w = clip.width
        val h = clip.height
        val wrong = listOf(
            emptyList(), List(5) { clip.whole() },
            listOf(PixelRegion(-1, 0, 10, 10)), listOf(PixelRegion(0, -1, 10, 10)),
            listOf(PixelRegion(0, 0, 0, 10)), listOf(PixelRegion(0, 0, 10, 0)),
            listOf(PixelRegion(w - 9, 0, 10, 10)), listOf(PixelRegion(0, h - 9, 10, 10)),
            listOf(PixelRegion(Long.MAX_VALUE, 0, 10, 10)), listOf(PixelRegion(0, 0, Long.MAX_VALUE, 10)),
        )
        for (regions in wrong) {
            host.follow().getOrThrow()
            host.step().getOrThrow()
            assertRefused("$regions", "invalid_region", host.see(*regions.toTypedArray()))
        }
        host.follow().getOrThrow()
        host.step().getOrThrow()
        assertEquals(1, host.see(PixelRegion(w - 32, h - 32, 32, 32)).getOrThrow().size)
    }

    @Test
    fun aFollowingSaysWhatItsNumbersAreMadeWith() {
        val host = host()
        host.open(clip()).getOrThrow()
        val started = host.follow().getOrThrow()
        val models = registry.getJSONArray("models")
        val lite = (0 until models.length()).map(models::getJSONObject).single { it.getString("variant") == "lite" }
        assertEquals(lite.getString("model_id"), started.modelId)
        assertEquals(lite.getString("version"), started.modelVersion)
        assertEquals(lite.getString("sha256"), started.modelSha256)
        assertEquals("1.4.0", started.runtimeVersion)
        assertEquals("libyuv", host.step().getOrThrow()!!.converter)
        assertRefused("model", "model_unknown", start<FollowingStarted> { host.startFollowing("a", "heavy", it) }.await())
    }

    @Test
    fun cancellingReturnsAtOnceAndEndsTheRunningCall() {
        val video = clip()
        for ((event, nth) in listOf("image.get" to 5, "detect" to 3)) { // open takes the first image
            val gate = Gate(event, nth)
            val host = host(gate.probe)
            val clip = host.open(video).getOrThrow()
            host.follow().getOrThrow()
            var held = start<NextFrame?> { host.next("a", it) }
            var running: Answer<List<SeenPoses>>? = null
            if (event == "detect") {
                held.await()
                running = start { host.look("a", List(4) { clip.whole() }, it) }
            } else {
                repeat(nth - 2) {
                    held.await().getOrThrow()
                    held = start { host.next("a", it) }
                }
            }
            gate.await()
            onMain { host.cancel("a") } // comes back although the worker is held
            assertFalse("$event: answered while held", running?.isGiven ?: held.isGiven)
            gate.release()
            assertRefused(event, "cancelled", running?.await() ?: held.await())
            assertEquals("$event: nothing more was started", nth, gate.probe.count(event))
            assertRefused("$event: afterwards", "not_following", host.step())
            host.follow().getOrThrow()
            assertEquals("$event: from the start", 0L, host.step().getOrThrow()!!.index)
            host.end()
            gate.probe.assertReleased(event)
        }
    }

    @Test
    fun cancellingALoadOrAnOpeningLeavesNothing() {
        val video = clip()
        val loading = Gate("model.create")
        val host = host(loading.probe)
        host.open(video).getOrThrow()
        val follow = start<FollowingStarted> { host.startFollowing("a", "lite", it) }
        loading.await()
        onMain { host.cancel("a") }
        loading.release()
        assertRefused("load", "cancelled", follow.await())
        host.end()
        loading.probe.assertReleased("load")

        val opening = Gate("codec.create")
        val second = host(opening.probe)
        val open = start<OpenedClip> { second.open("a", video.path, it) }
        opening.await()
        onMain { second.cancel("a") }
        opening.release()
        assertRefused("open", "cancelled", open.await())
        assertRefused("never opened", "not_open", second.show(0))
        opening.probe.assertReleased("open")
        second.open(video).getOrThrow() // the name is free
    }

    /** The work is done and only its answer waits for the main thread when the session is cancelled. */
    @Test
    fun aLateAnswerIsAnErrorAndNeverData() {
        val video = clip()
        for (closing in listOf(false, true)) {
            val converted = CountDownLatch(4)
            val probe = Recorder { event, _ -> if (event == "output.released") converted.countDown() }
            val host = host(probe)
            host.open(video).getOrThrow()
            host.follow().getOrThrow()
            host.step().getOrThrow()
            val late = Answer<NextFrame?>()
            val closed = Answer<Unit>()
            onMain {
                while (converted.count > 1) converted.countDown()
                host.next("a", late::give)
                assertTrue(converted.await(60, TimeUnit.SECONDS))
                Thread.sleep(300)
                if (closing) host.close("a", closed::give) else host.cancel("a")
            }
            assertRefused("closing $closing", "cancelled", late.await())
            if (closing) closed.await().getOrThrow() else host.end()
            probe.assertReleased("closing $closing")
        }
    }

    @Test
    fun closingTwiceOrDuringWorkReleasesEverything() {
        val video = clip()
        val gate = Gate("detect")
        val host = host(gate.probe)
        host.end("never opened")
        val clip = host.open(video).getOrThrow()
        host.follow().getOrThrow()
        host.step().getOrThrow()
        val look = start<List<SeenPoses>> { host.look("a", listOf(clip.whole()), it) }
        gate.await()
        val first = start<Unit> { host.close("a", it) }
        val second = start<Unit> { host.close("a", it) }
        gate.release()
        assertRefused("look", "cancelled", look.await())
        first.await().getOrThrow()
        second.await().getOrThrow()
        host.end()
        gate.probe.assertReleased("closed")
        assertRefused("next", "not_open", host.step())
        assertRefused("show", "not_open", host.show(0))
        assertRefused("follow", "not_open", host.follow())
        host.open(video).getOrThrow()
        assertRefused("same name", "already_open", host.open(video))
        host.show(0).getOrThrow() // the first is still there
    }

    @Test
    fun aDetachedHostReleasesEverythingAndAnswersNobody() {
        val gate = Gate("detect")
        val host = host(gate.probe)
        val clip = host.open(clip()).getOrThrow()
        host.follow().getOrThrow()
        host.step().getOrThrow()
        val look = start<List<SeenPoses>> { host.look("a", listOf(clip.whole()), it) }
        gate.await()
        onMain { host.detach() }
        gate.release()
        val until = System.nanoTime() + 30_000_000_000
        while (gate.probe.count("model.released") == 0 && System.nanoTime() < until) { // the last step
            Thread.sleep(50)
        }
        onMain {} // whatever was posted has run
        gate.probe.assertReleased("detached")
        assertFalse(look.isGiven)
        assertRefused("afterwards", "cancelled", host.step())
    }

    @Test
    fun onlyOneSessionIsFollowedAtATime() {
        val video = clip()
        val host = host()
        host.open(video, "a").getOrThrow()
        host.open(video, "b").getOrThrow()
        host.follow("a").getOrThrow()
        host.step("a").getOrThrow()
        assertRefused("follow", "busy", host.follow("b"))
        assertRefused("show", "busy", host.show(0, id = "b"))
        assertEquals(1L, host.step("a").getOrThrow()!!.index)
        host.show(0, id = "a").getOrThrow()
        assertEquals("a preview does not move it", 2L, host.step("a").getOrThrow()!!.index)
        onMain { host.cancel("a") }
        host.follow("b").getOrThrow()
        assertEquals(0L, host.step("b").getOrThrow()!!.index)
    }

    @Test
    fun brokenClipsAreRefusedWithTheirCodeAndProvenCause() {
        val bad = videos.filter { it.startsWith("bad_") }
        assumeTrue(bad.isNotEmpty())
        for (name in bad) {
            val code = name.removePrefix("bad_").substringBefore("__")
            val probe = Recorder()
            val host = host(probe)
            val video = copy(name)
            if (code == "unsupported_size_change") {
                host.open(video).getOrThrow()
                host.follow().getOrThrow()
                var step = host.step()
                while (step.getOrNull() != null) step = host.step()
                assertRefused(name, code, step)
                host.end()
            } else {
                val cause = CAUSES[name.substringAfter("__").substringBeforeLast(".")]
                assertRefused(name, code, host.open(video), cause)
                assertRefused("$name again", code, host.open(video), cause)
            }
            probe.assertReleased(name)
        }
        val host = host()
        assertRefused("absent", "file_missing", host.open(File(target.cacheDir, "absent.mp4")))
        val closed = File(target.cacheDir, "closed.mp4").apply { writeBytes(ByteArray(100)) }
        Os.chmod(closed.path, 0)
        try {
            assertRefused("no permission", "file_missing", host.open(closed), "permission")
        } finally {
            Os.chmod(closed.path, 384) // 0600
            closed.delete()
        }
    }

    @Test
    fun aFailedStepReportsItsCodeAndReleasesEverything() {
        val video = clip()
        val failures = listOf(
            Triple("extractor.open", IllegalStateException("injected"), "internal_error"),
            Triple("codec.create", RuntimeException("injected"), "decode_unsupported"),
            Triple("codec.configure", IllegalStateException("injected"), "decode_unsupported"),
            Triple("codec.start", IllegalStateException("injected"), "decode_unsupported"),
            Triple("image.get", IllegalStateException("injected"), "decode_failed"),
            Triple("convert", IllegalArgumentException("injected"), "convert_failed"),
            Triple("model.create", RuntimeException("injected"), "model_load_failed"),
            Triple("detect", RuntimeException("injected"), "inference_failed"),
        )
        for ((event, thrown, code) in failures) {
            // The second time, so that opening works and following does not; model and detect at once.
            val nth = if (event == "model.create" || event == "detect") 1 else 2
            val probe = Recorder { name, n -> if (name == event && n == nth) throw thrown }
            val host = host(probe)
            val clip = host.open(video).getOrThrow()
            fun attempt(): Result<*> {
                host.follow().onFailure { return Result.failure<Unit>(it) }
                host.step().onFailure { return Result.failure<Unit>(it) }
                return host.see(clip.whole())
            }
            assertRefused(event, code, attempt())
            assertRefused("$event ends it", "not_following", host.step())
            attempt().getOrThrow()
            host.end()
            probe.assertReleased(event)
        }
    }

    /** 14400 = 60 s at 240 pictures a second, the hard stop of the Python reference. */
    @Test
    fun aClipOfTheMostFramesIsListedAndOneMoreIsRefused() {
        val most = made("most.mp4", madeVideo(samples = 14_400, timescale = 240))
        val times = sourceTimesUs(most)
        assertEquals(14_400, times.size)
        assertEquals(0L, times.first())
        assertEquals("14399 / 240 s", 59_995_833.0, times.last().toDouble(), 1.0)

        val probe = Recorder()
        val over = made("over.mp4", madeVideo(samples = 14_401, timescale = 241))
        val refused = runCatching { sourceTimesUs(over, probe) }.exceptionOrNull()
        assertEquals("too_many_frames", (refused as? SpikeError)?.code)
        probe.assertReleased("one more")
    }

    @Test
    fun aSmallFileThatDeclaresMillionsOfFramesIsRefusedQuickly() {
        val video = made("millions.mp4", madeVideo(samples = 3_000_000, timescale = 60_000))
        assertTrue("${video.length()} bytes", video.length() < 200_000)
        val probe = Recorder()
        val host = host(probe)
        for (attempt in 1..2) {
            val started = System.nanoTime()
            assertRefused("attempt $attempt", "too_many_frames", host.open(video))
            val ms = (System.nanoTime() - started) / 1_000_000
            assertTrue("attempt $attempt took $ms ms", ms < 10_000)
        }
        probe.assertReleased("millions")
    }

    @Test
    fun aPictureLargerThan8kIsRefusedBeforeADecoderIsMade() {
        // The decoder is refused here in any case: only whether it was asked for matters.
        fun decodersAskedFor(name: String, video: ByteArray): Int {
            val probe = Recorder { event, _ -> if (event == "codec.create") throw RuntimeException("injected") }
            assertRefused(name, "decode_unsupported", host(probe).open(made("size.mp4", video)))
            probe.assertReleased(name)
            return probe.count("codec.create")
        }
        assertEquals(1, decodersAskedFor("8192 x 4320", madeVideo(width = 8192, height = 4320)))
        assertEquals(1, decodersAskedFor("4320 x 8192", madeVideo(width = 4320, height = 8192)))
        assertEquals(0, decodersAskedFor("one row more", madeVideo(width = 8192, height = 4321)))
        assertEquals(0, decodersAskedFor("the track", madeVideo(width = 16_384, height = 16_384)))
        assertEquals(0, decodersAskedFor("only the stream", madeVideo(sps = SPS_16384_X_16384)))
    }

    /** Whatever the track said, no buffer or bitmap is made for a decoded picture above the limit. */
    @Test
    fun aDecodedPictureLargerThan8kIsRefused() {
        fun code(width: Int, height: Int): String? {
            val none = ByteBuffer.allocate(0)
            val made = runCatching { YuvPlanes(none, width, none, none, width, 2, 0, 0, width, height) }
            return made.exceptionOrNull()?.let { (it as? SpikeError)?.code ?: it.javaClass.simpleName }
        }
        assertNull(code(8192, 4320))
        assertNull(code(4320, 8192))
        assertEquals("decode_unsupported", code(8192, 4321))
        assertEquals("the area does not fit an Int", "decode_unsupported", code(65_536, 65_536))
    }

    /** 100 MB of 8-byte boxes: with a video track one check reads them all, without one the other. */
    @Test
    fun cancellingIsHeardWhileAFileIsChecked() {
        val ordinary = clip()
        for ((case, start) in listOf("video" to madeVideo(), "sound only" to madeSound())) {
            val video = made("tiny_boxes.mp4", start)
            try {
                val boxes = ByteArray(1_000_000) { i -> TINY_BOX[i % TINY_BOX.size] }
                video.outputStream().use { out ->
                    out.write(start)
                    repeat(99) { out.write(boxes) }
                }
                val checking = CountDownLatch(1)
                val probe = Recorder { event, _ -> if (event == "file.check") checking.countDown() }
                val host = host(probe)
                val open = start<OpenedClip> { host.open("a", video.path, it) }
                assertTrue("$case: never checked", checking.await(60, TimeUnit.SECONDS))
                Thread.sleep(300)
                assertFalse("$case: the check was over before the cancel", open.isGiven)
                val cancelled = System.nanoTime()
                onMain { host.cancel("a") }
                assertRefused(case, "cancelled", open.await())
                val ms = (System.nanoTime() - cancelled) / 1_000_000
                assertTrue("$case: heard after $ms ms", ms < 1_000)
                assertEquals("$case: went on after the check", 0, probe.count("codec.create"))
                host.open(ordinary).getOrThrow()
                host.end()
                probe.assertReleased(case)
            } finally {
                video.delete()
            }
        }
    }

    @Test
    fun boxesNestedWithoutEndAreNoVideoTrack() {
        val levels = 100_000
        val nested = ByteBuffer.allocate(8 * levels)
        for (level in 0 until levels) nested.putInt(8 * (levels - level)).put("moov".toByteArray())
        assertRefused("sound only", "no_video_track", host().open(made("sound.mp4", madeSound())))
        assertRefused("nested", "no_video_track", host().open(made("nested.mp4", madeSound() + nested.array())))
    }

    /** One model, decoder or set of buffers left behind each time would be tens of megabytes. */
    @Test
    fun memoryIsGivenBack() {
        val video = clip()
        val host = host()
        fun cycle() {
            val clip = host.open(video).getOrThrow()
            host.show(1).getOrThrow()
            host.follow().getOrThrow()
            repeat(3) {
                host.step().getOrThrow()
                host.see(clip.whole(), PixelRegion(0, 0, clip.width / 2, clip.height)).getOrThrow()
            }
            host.end()
        }

        fun heap(): Long {
            repeat(3) {
                Runtime.getRuntime().gc()
                System.runFinalization()
                Thread.sleep(200)
            }
            return Debug.getNativeHeapAllocatedSize()
        }
        repeat(3) { cycle() }
        val before = heap()
        repeat(8) { cycle() }
        val grown = (heap() - before) / 1_000_000.0
        assertTrue("$grown MB more after 8 sessions", grown < 30)
    }

    private companion object {
        val TINY_BOX = byteArrayOf(0, 0, 0, 8) + "free".toByteArray()

        val PAIRS = listOf(
            "extractor.created" to "extractor.released",
            "codec.created" to "codec.released",
            "model.created" to "model.released",
            "image.acquired" to "image.closed",
            "output.dequeued" to "output.released",
        )

        /** By the name of the case; every other broken clip has a code and no proven cause. */
        val CAUSES = mapOf(
            "cut_off" to "cutOff",
            "hevc_main10" to "tenBit",
            "hdr10" to "tenBit",
            "main10_sdr" to "tenBit",
            "hlg" to "hdrTransfer",
            "hlg_stream709_box" to "hdrTransfer",
            "hlg_box709_stream" to "hdrTransfer",
            "pq_8bit" to "hdrTransfer",
            "bt2020_sdr" to "wideColour",
            "bt2020_stream_only" to "wideColour",
            "bt2020_box_only" to "wideColour",
        )
    }
}
