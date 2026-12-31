package app.arty.pose

import android.graphics.Bitmap
import android.os.Build
import com.google.mediapipe.framework.image.BitmapImageBuilder
import com.google.mediapipe.tasks.vision.core.RunningMode
import com.google.mediapipe.tasks.vision.poselandmarker.PoseLandmarker
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.io.File

/** `look` and `colours` are for a few people in one frame, not a way to carry pictures to Dart. */
const val MAX_REGIONS = 4
const val MAX_POSITIONS = 3200
private const val JPEG_QUALITY = 85
private const val VALUES_PER_LANDMARK = 5

/**
 * One clip and, while it is followed, its decoder, model and held frame. It says what is in a picture
 * and never whom to follow (ADR-033). One thread uses it; every `guard` throws to stop a call.
 */
internal class PoseSession(
    private val video: File,
    private val models: PoseModels,
    private val converterName: String,
    private val probe: Probe,
) : AutoCloseable {
    private var times = LongArray(0)
    private var model: Model? = null
    private var following: Following? = null

    val isFollowing: Boolean get() = following != null

    /** Checks the whole clip and decodes its first frame. Nothing is held afterwards. */
    fun open(guard: () -> Unit): OpenedClip = ClipReader.open(video, probe, guard = guard).use { reader ->
        guard()
        val listed = sourceTimesUs(video, probe, guard)
        checkLength(listed, reader.declaredUs)
        val stored = reader.next(guard) { image, _ -> YuvPlanes.of(image).let { it.width to it.height } }
            ?.picture ?: throw SpikeError("no_frames")
        times = listed
        val turned = reader.rotation == 90 || reader.rotation == 270
        OpenedClip(
            width = (if (turned) stored.second else stored.first).toLong(),
            height = (if (turned) stored.first else stored.second).toLong(),
            rotationDegrees = reader.rotation.toLong(),
            sourceTimesUs = listed.copyOf(),
            declaredDurationUs = reader.declaredUs,
            mimeType = reader.mime,
            decoderName = reader.decoderName,
        )
    }

    /** ADR-023 with the frames' own times, as the extractor and the Python reference count it. */
    private fun checkLength(listed: LongArray, declaredUs: Long?) {
        if (listed.isEmpty()) throw SpikeError("no_frames")
        val shown = listed.map { toMilliseconds(it) - toMilliseconds(listed.first()) }.distinct()
        if (shown.last() >= MAX_DURATION_MS) throw SpikeError("clip_too_long")
        if (declaredUs == null) {
            // No declared length: the last frame lasts as long as the gap before it.
            val gap = if (shown.size < 2) 0 else shown.last() - shown[shown.size - 2]
            val end = shown.last() + gap
            if (end > MAX_DURATION_MS) throw SpikeError("clip_too_long")
            if (end <= 0) throw SpikeError("duration_invalid")
        }
    }

    /** With a decoder of its own, so a following goes on from where it is. */
    fun showFrame(index: Long, maxSide: Long, variant: String, guard: () -> Unit): ShownPicture {
        if (index < 0 || index >= times.size) throw SpikeError("frame_unknown")
        if (maxSide < 1) throw SpikeError("invalid_size")
        val target = times[index.toInt()]
        return withModel(variant) { model ->
            guard()
            val show = { bitmap: Bitmap ->
                guard()
                val seen = detect(model, bitmap, PixelRegion(0, 0, bitmap.width.toLong(), bitmap.height.toLong()))
                guard()
                shown(bitmap, maxSide, target, seen)
            }
            // A file whose sync frames are marked wrongly is decoded from its start instead.
            frameAt(target, false, guard, show) ?: frameAt(target, true, guard, show)
                ?: throw SpikeError("frame_missing")
        }
    }

    private fun <R : Any> frameAt(
        target: Long,
        fromStart: Boolean,
        guard: () -> Unit,
        use: (Bitmap) -> R,
    ): R? = ClipReader.open(video, probe, guard = guard).use { reader ->
        UprightPictures(converterName, reader.rotation).use { pictures ->
            if (!fromStart) reader.startNear(target)
            reader.next(guard, { it >= target }, pictures::of)
                ?.takeIf { it.timeUs == target }?.let { use(it.picture) }
        }
    }

    private fun shown(bitmap: Bitmap, maxSide: Long, timeUs: Long, seen: SeenPoses): ShownPicture {
        val longest = maxOf(bitmap.width, bitmap.height)
        val small = if (longest <= maxSide) {
            bitmap
        } else {
            val scale = maxSide.toDouble() / longest
            Bitmap.createScaledBitmap(
                bitmap,
                Math.round(bitmap.width * scale).toInt().coerceAtLeast(1),
                Math.round(bitmap.height * scale).toInt().coerceAtLeast(1),
                true,
            )
        }
        try {
            val jpeg = ByteArrayOutputStream()
            if (!small.compress(Bitmap.CompressFormat.JPEG, JPEG_QUALITY, jpeg)) throw SpikeError("preview_failed")
            return ShownPicture(jpeg.toByteArray(), small.width.toLong(), small.height.toLong(), timeUs, seen)
        } finally {
            if (small !== bitmap) small.recycle()
        }
    }

    /** Starts at the first frame, also when the clip was already being followed. */
    fun startFollowing(variant: String, guard: () -> Unit): FollowingStarted {
        stopFollowing()
        val used = hold(variant)
        guard()
        val reader = ClipReader.open(video, probe, guard = guard)
        following = Following(reader, used.landmarker, UprightPictures(converterName, reader.rotation))
        return FollowingStarted(
            modelId = used.spec.getString("model_id"),
            modelVersion = used.spec.getString("version"),
            modelSha256 = used.spec.getString("sha256"),
            runtime = POSE_RUNTIME,
            runtimeVersion = POSE_RUNTIME_VERSION,
            maxPoses = NUM_POSES.toLong(),
            decoderName = reader.decoderName,
            decoderVersion = "api${Build.VERSION.SDK_INT}",
        )
    }

    fun next(guard: () -> Unit): NextFrame? = whileFollowing { now ->
        now.held = null // its buffer is about to be used again
        val frame = now.reader.next(guard, convert = now.pictures::of)
        if (frame == null) {
            stopFollowing()
            return@whileFollowing null
        }
        now.held = frame.picture
        now.index++
        NextFrame(
            index = now.index.toLong(),
            sourceTimeUs = frame.timeUs,
            asListed = times.getOrNull(now.index) == frame.timeUs,
            converter = now.pictures.lastImplementation,
        )
    }

    fun look(regions: List<PixelRegion>, guard: () -> Unit): List<SeenPoses> = whileFollowing { now ->
        val bitmap = now.held ?: throw SpikeError("no_frame")
        if (regions.isEmpty() || regions.size > MAX_REGIONS || regions.any { !it.isInside(bitmap) }) {
            throw SpikeError("invalid_region")
        }
        regions.map { region ->
            guard()
            detect(now.landmarker, bitmap, region)
        }
    }

    fun colours(xy: IntArray): ByteArray = whileFollowing { now ->
        val bitmap = now.held ?: throw SpikeError("no_frame")
        if (xy.size % 2 != 0 || xy.size / 2 > MAX_POSITIONS) throw SpikeError("invalid_positions")
        val rgb = ByteArray(xy.size / 2 * 3)
        for (i in 0 until xy.size / 2) {
            val pixel = bitmap.getPixel(
                xy[2 * i].coerceIn(0, bitmap.width - 1),
                xy[2 * i + 1].coerceIn(0, bitmap.height - 1),
            )
            rgb[3 * i] = (pixel shr 16).toByte()
            rgb[3 * i + 1] = (pixel shr 8).toByte()
            rgb[3 * i + 2] = pixel.toByte()
        }
        rgb
    }

    /** The model stays for the next look at this clip. */
    fun stopFollowing() {
        following?.close()
        following = null
    }

    override fun close() {
        stopFollowing()
        dropModel()
    }

    /** After any error the held frame and the decoder's place cannot be trusted: it ends. */
    private fun <R> whileFollowing(work: (Following) -> R): R {
        val now = following ?: throw SpikeError("not_following")
        try {
            return work(now)
        } catch (error: Throwable) {
            stopFollowing()
            throw error
        }
    }

    private fun PixelRegion.isInside(bitmap: Bitmap): Boolean =
        width in 1..bitmap.width.toLong() && height in 1..bitmap.height.toLong() &&
            left in 0..bitmap.width - width && top in 0..bitmap.height - height

    /** The poses of one region, mapped to shares of the picture as `Region.to_picture` in Python. */
    private fun detect(landmarker: PoseLandmarker, bitmap: Bitmap, region: PixelRegion): SeenPoses {
        val whole = region.width == bitmap.width.toLong() && region.height == bitmap.height.toLong()
        val part = if (whole) {
            bitmap
        } else {
            Bitmap.createBitmap(
                bitmap, region.left.toInt(), region.top.toInt(), region.width.toInt(), region.height.toInt(),
            )
        }
        try {
            val result = try {
                probe.at("detect")
                landmarker.detect(BitmapImageBuilder(part).build())
            } catch (error: RuntimeException) {
                throw SpikeError("inference_failed", error.javaClass.simpleName)
            }
            return SeenPoses(
                result.landmarks().map { pose ->
                    val values = DoubleArray(pose.size * VALUES_PER_LANDMARK)
                    pose.forEachIndexed { i, point ->
                        val at = i * VALUES_PER_LANDMARK
                        values[at] = (region.left + point.x().toDouble() * region.width) / bitmap.width
                        values[at + 1] = (region.top + point.y().toDouble() * region.height) / bitmap.height
                        values[at + 2] = point.z().toDouble() * region.width / bitmap.width
                        values[at + 3] = point.visibility().orElse(Float.NaN).toDouble()
                        values[at + 4] = point.presence().orElse(Float.NaN).toDouble()
                    }
                    values
                },
            )
        } finally {
            if (part !== bitmap) part.recycle()
        }
    }

    /** The held model when it is [variant]; during a following with the other one, a second for once. */
    private fun <R> withModel(variant: String, work: (PoseLandmarker) -> R): R {
        if (!isFollowing || model?.variant == variant) return work(hold(variant).landmarker)
        val once = load(variant)
        try {
            return work(once.landmarker)
        } finally {
            once.close()
        }
    }

    private fun hold(variant: String): Model {
        model?.takeIf { it.variant == variant }?.let { return it }
        dropModel() // before the next is loaded: never both
        return load(variant).also { model = it }
    }

    private fun load(variant: String): Model {
        val spec = models.spec(variant)
        return Model(variant, spec, models.create(spec, RunningMode.IMAGE), probe).also { probe.at("model.created") }
    }

    private fun dropModel() {
        model?.close()
        model = null
    }

    private class Model(
        val variant: String,
        val spec: JSONObject,
        val landmarker: PoseLandmarker,
        private val probe: Probe,
    ) : AutoCloseable {
        override fun close() = quietly("landmarker") {
            landmarker.close()
            probe.at("model.released")
        }
    }

    private class Following(
        val reader: ClipReader,
        val landmarker: PoseLandmarker,
        val pictures: UprightPictures,
    ) : AutoCloseable {
        var index = -1
        var held: Bitmap? = null

        override fun close() {
            held = null
            quietly("bitmap") { pictures.close() }
            reader.close()
        }
    }
}
