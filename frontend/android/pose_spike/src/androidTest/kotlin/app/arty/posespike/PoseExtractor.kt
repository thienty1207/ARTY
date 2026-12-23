package app.arty.posespike

import android.content.Context
import android.graphics.Bitmap
import android.graphics.ImageFormat
import android.media.Image
import android.media.MediaCodec
import android.media.MediaCodecInfo
import android.media.MediaExtractor
import android.media.MediaFormat
import android.media.MediaMetadataRetriever
import android.os.Build
import android.os.Debug
import android.os.SystemClock
import android.util.Log
import com.google.mediapipe.framework.image.BitmapImageBuilder
import com.google.mediapipe.tasks.core.BaseOptions
import com.google.mediapipe.tasks.vision.core.RunningMode
import com.google.mediapipe.tasks.vision.poselandmarker.PoseLandmarker
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.io.IOException
import java.io.RandomAccessFile
import java.nio.ByteBuffer
import java.security.MessageDigest
import java.util.concurrent.atomic.AtomicBoolean

/** Stable error codes, the same names as the Python reference where the case is the same. */
class SpikeError(val code: String, detail: String = "") :
    Exception(if (detail.isEmpty()) code else "$code: $detail")

/** Wall-clock milliseconds measured on this device; never estimated. */
class Timings {
    var modelInitMs = 0.0
    var decodeMs = 0.0
    var preprocessMs = 0.0
    var inferenceMs = 0.0
    var totalMs = 0.0
    val inferenceEachMs = ArrayList<Double>()
    var pssBeforeKb = 0L
    var pssPeakKb = 0L
    var codecName = ""
    var expectedFrames: Int? = null

    fun toJson(): JSONObject {
        val warm = inferenceEachMs.drop(1).sorted()
        return JSONObject()
            .put("model_init_ms", round2(modelInitMs))
            .put("decode_ms", round2(decodeMs))
            .put("preprocess_ms", round2(preprocessMs))
            .put("inference_ms", round2(inferenceMs))
            .put("total_ms", round2(totalMs))
            .put("first_inference_ms", inferenceEachMs.firstOrNull()?.let(::round2) ?: JSONObject.NULL)
            .put("warm_inference_median_ms", warm.getOrNull(warm.size / 2)?.let(::round2) ?: JSONObject.NULL)
            .put("pss_before_kb", pssBeforeKb)
            .put("pss_peak_kb", pssPeakKb)
            .put("codec", codecName)
            .put("container_frame_count", expectedFrames ?: JSONObject.NULL)
    }

    private fun round2(value: Double) = Math.round(value * 100) / 100.0
}

private const val MAX_SIZE_BYTES = 100_000_000L
private const val MAX_DURATION_MS = 60_000L
private const val MIN_VISIBILITY = 0.5f
private const val MIN_PRESENCE = 0.5f
private const val EDGE_MARGIN = 0.02f
private const val NUM_POSES = 2
private const val STALL_MS = 15_000L
private val MP4_BRANDS = setOf( // as MediaProbeHandler (S002)
    "isom", "iso2", "iso3", "iso4", "iso5", "iso6", "mp41", "mp42", "avc1", "mmp4",
    "m4v ", "dash", "f4v ",
)
private val QUICKTIME_FIRST_BOXES = setOf("moov", "mdat", "wide", "free", "skip", "pnot")

private val MEDIA_BOXES = setOf("moov", "mdat", "moof")

/**
 * A media box that declares more bytes than the file holds: a partial copy or download, which
 * MediaExtractor reads partway without any error (as `is_cut_off` of the Python reference).
 */
private fun isCutOff(video: File): Boolean = RandomAccessFile(video, "r").use { file ->
    val size = file.length()
    val header = ByteArray(16)
    var offset = 0L
    while (size - offset >= 8) {
        val available = minOf(header.size.toLong(), size - offset).toInt()
        file.seek(offset)
        file.readFully(header, 0, available)
        val box = String(header, 4, 4, Charsets.ISO_8859_1)
        var length = ByteBuffer.wrap(header, 0, 4).int.toLong() and 0xffffffffL
        var minimum = 8L
        if (length == 1L) { // a 64-bit size follows the type
            if (available < 16) return box in MEDIA_BOXES
            length = ByteBuffer.wrap(header, 8, 8).long
            minimum = 16L
            if (length < 0) return box in MEDIA_BOXES
        } else if (length == 0L) {
            return false // runs to the end of the file
        }
        if (length < minimum) return false
        if (length > size - offset) return box in MEDIA_BOXES
        offset += length
    }
    false
}

/** A file the extractor cannot read: recognisably another container, or not a video at all. */
private fun unreadable(video: File, detail: String): SpikeError {
    val head = ByteArray(4)
    val other = video.inputStream().use { it.read(head) == 4 } &&
        (String(head, Charsets.ISO_8859_1) == "RIFF" || // AVI
            head.contentEquals(byteArrayOf(0x1A, 0x45, 0xDF.toByte(), 0xA3.toByte()))) // Matroska
    return SpikeError(if (other) "unsupported_container" else "not_a_video", detail)
}

private fun now() = SystemClock.elapsedRealtimeNanos() / 1e6

private const val TAG = "pose_spike"

/** Cleanup steps are independent: one that fails must not keep the others from running. */
private inline fun quietly(step: String, block: () -> Unit) {
    try {
        block()
    } catch (error: Exception) {
        Log.w(TAG, "cleanup of $step failed: ${error.javaClass.simpleName}")
    }
}

/**
 * One clip at a time: decoder and model are created for it and always released. Frames are converted
 * one by one into the same buffers; nothing keeps the video in memory.
 */
class PoseExtractor(private val context: Context, private val registry: JSONObject) {

    /**
     * Returns only if nothing cancelled it: the stages "open", "model_init", "model_ready",
     * "inference", "inferred" (both per frame) and "publish" (just before returning) each end with a
     * cancellation check. [onStage] runs right before the check, so a test can cancel there.
     */
    fun extract(
        video: File,
        variant: String,
        clipId: String,
        cancelled: AtomicBoolean = AtomicBoolean(false),
        timeoutMs: Long = 600_000,
        onStage: (String) -> Unit = {},
        onFrame: (Int) -> Unit = {},
    ): Pair<JSONObject, Timings> {
        val checkpoint: (String) -> Unit = { stage ->
            onStage(stage)
            if (cancelled.get()) throw SpikeError("cancelled")
        }
        val started = now()
        val deadline = started + timeoutMs
        val timings = Timings()
        timings.pssBeforeKb = Debug.getPss()
        timings.pssPeakKb = timings.pssBeforeKb
        checkpoint("open")
        val spec = modelSpec(variant)
        if (!video.isFile) throw SpikeError("file_missing")
        if (video.length() == 0L) throw SpikeError("file_empty")
        if (video.length() > MAX_SIZE_BYTES) throw SpikeError("file_too_large")

        val extractor = MediaExtractor()
        var codec: MediaCodec? = null
        var landmarker: PoseLandmarker? = null
        try {
            try {
                extractor.setDataSource(video.path)
            } catch (error: IOException) {
                throw unreadable(video, error.javaClass.simpleName)
            }
            if (extractor.trackCount == 0) throw unreadable(video, "no readable track")
            if (!isMp4OrMov(video)) throw SpikeError("unsupported_container")
            val track = (0 until extractor.trackCount).firstOrNull {
                extractor.getTrackFormat(it).getString(MediaFormat.KEY_MIME)?.startsWith("video/") == true
            } ?: throw SpikeError("no_video_track")
            if (isCutOff(video)) throw SpikeError("decode_failed", "the file is cut off")
            val source = metadata(video)
            timings.expectedFrames = source.frames
            val format = extractor.getTrackFormat(track)
            // ADR-023, inclusive and without slack, as the Python reference: the video track's
            // length, else the container's (a longer sound track stretches it). Frames are checked
            // again while decoding.
            val trackUs = if (format.containsKey(MediaFormat.KEY_DURATION)) {
                format.getLong(MediaFormat.KEY_DURATION)
            } else {
                0L
            }
            extractor.selectTrack(track)
            // Android counts an initial empty edit (a first frame shown late) in the track's
            // length, FFmpeg does not; the limit is measured from the first frame.
            val firstSampleUs = maxOf(0L, extractor.sampleTime)
            val declaredUs = when {
                trackUs > firstSampleUs -> trackUs - firstSampleUs
                trackUs > 0 -> trackUs
                else -> source.durationMs?.takeIf { it > 0 }?.let { it * 1000 }
            }
            if (declaredUs != null && declaredUs > MAX_DURATION_MS * 1000) throw SpikeError("clip_too_long")
            val mime = format.getString(MediaFormat.KEY_MIME)!!
            format.setInteger(
                MediaFormat.KEY_COLOR_FORMAT,
                MediaCodecInfo.CodecCapabilities.COLOR_FormatYUV420Flexible,
            )
            val decoder = try {
                MediaCodec.createDecoderByType(mime)
            } catch (error: Exception) {
                throw SpikeError("decode_unsupported", "$mime ${error.javaClass.simpleName}")
            }
            codec = decoder // released below even when configure or start fails
            try {
                decoder.configure(format, null, null, 0) // no surface: frames are never rotated for us
                decoder.start()
            } catch (error: Exception) {
                throw SpikeError("decode_unsupported", "$mime ${error.javaClass.simpleName}")
            }
            timings.codecName = decoder.name

            checkpoint("model_init")
            val initStarted = now()
            landmarker = createLandmarker(spec)
            timings.modelInitMs = now() - initStarted
            checkpoint("model_ready")

            val run = Run(source.rotation, landmarker, timings, onFrame, checkpoint)
            drain(extractor, decoder, run, cancelled, deadline)
            if (run.frames.length() == 0) throw SpikeError("no_frames")
            if (declaredUs == null) {
                // No declared length: the last frame lasts as long as the gap before it (as Python).
                val end = run.lastPts + run.lastGap
                if (end > MAX_DURATION_MS) throw SpikeError("clip_too_long")
                if (end <= 0) throw SpikeError("duration_invalid")
            }
            timings.totalMs = now() - started
            timings.pssPeakKb = maxOf(timings.pssPeakKb, Debug.getPss())
            val sequence = sequence(run, spec, clipId, mime, decoder.name)
            checkpoint("publish") // the completion point: after this the result exists
            return sequence to timings
        } finally {
            quietly("landmarker") { landmarker?.close() }
            codec?.let {
                quietly("decoder stop") { it.stop() }
                quietly("decoder release") { it.release() }
            }
            quietly("extractor") { extractor.release() }
        }
    }

    private fun modelSpec(variant: String): JSONObject {
        val models = registry.getJSONArray("models")
        for (i in 0 until models.length()) {
            val model = models.getJSONObject(i)
            if (model.getString("variant") == variant) return model
        }
        throw SpikeError("model_unknown", variant)
    }

    private fun createLandmarker(spec: JSONObject): PoseLandmarker {
        val name = spec.getString("file_name")
        val bytes = try {
            context.assets.open(name).use { it.readBytes() }
        } catch (error: IOException) {
            throw SpikeError("model_missing", name)
        }
        if (bytes.size.toLong() != spec.getLong("size_bytes")) throw SpikeError("model_size_mismatch", name)
        val digest = MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }
        if (digest != spec.getString("sha256")) throw SpikeError("model_checksum_mismatch", name)
        val buffer = ByteBuffer.allocateDirect(bytes.size) // exactly the verified bytes are loaded
        buffer.put(bytes).rewind()
        val options = PoseLandmarker.PoseLandmarkerOptions.builder()
            .setBaseOptions(BaseOptions.builder().setModelAssetBuffer(buffer).build())
            .setRunningMode(RunningMode.VIDEO)
            .setNumPoses(NUM_POSES)
            .build()
        return try {
            PoseLandmarker.createFromOptions(context, options)
        } catch (error: RuntimeException) {
            throw SpikeError("model_load_failed", error.javaClass.simpleName)
        }
    }

    /** What the retriever says: the container's length (longest track), rotation and frame count. */
    private class SourceMetadata(val rotation: Int, val frames: Int?, val durationMs: Long?)

    private fun metadata(video: File): SourceMetadata {
        val retriever = MediaMetadataRetriever()
        try {
            try {
                retriever.setDataSource(video.path)
            } catch (error: RuntimeException) {
                throw SpikeError("not_a_video", error.javaClass.simpleName)
            }
            val rotation = retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_VIDEO_ROTATION)
                ?.toIntOrNull() ?: 0
            if (rotation !in listOf(0, 90, 180, 270)) throw SpikeError("unsupported_rotation")
            val frames = if (Build.VERSION.SDK_INT >= 28) {
                retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_VIDEO_FRAME_COUNT)?.toIntOrNull()
            } else {
                null
            }
            val duration = retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION)?.toLongOrNull()
            return SourceMetadata(rotation, frames, duration)
        } finally {
            quietly("retriever") { retriever.release() }
        }
    }

    /** As the Python reference: an MP4/QuickTime brand, or an old movie without `ftyp`. */
    private fun isMp4OrMov(video: File): Boolean = video.inputStream().use { input ->
        val head = ByteArray(12)
        if (input.read(head) < 12) return false
        val box = String(head, 4, 4, Charsets.ISO_8859_1)
        if (box != "ftyp") return box in QUICKTIME_FIRST_BOXES
        val brand = String(head, 8, 4, Charsets.ISO_8859_1)
        brand == "qt  " || brand.lowercase() in MP4_BRANDS
    }

    /** What one decode pass keeps: counts, frame records and reusable buffers. */
    private class Run(
        val rotation: Int,
        val landmarker: PoseLandmarker,
        val timings: Timings,
        val onFrame: (Int) -> Unit,
        val checkpoint: (String) -> Unit,
    ) {
        val frames = JSONArray()
        var origin: Long? = null
        var previous: Long? = null
        var converter: YuvConverter? = null
        var codedWidth = 0
        var codedHeight = 0
        var lastPts = 0L
        var lastGap = 0L // between the last two usable frame times
    }

    private fun drain(
        extractor: MediaExtractor,
        codec: MediaCodec,
        run: Run,
        cancelled: AtomicBoolean,
        deadline: Double,
    ) {
        val info = MediaCodec.BufferInfo()
        var inputDone = false
        var progress = now()
        while (true) {
            if (cancelled.get()) throw SpikeError("cancelled")
            if (now() > deadline) throw SpikeError("timeout")
            if (now() - progress > STALL_MS) throw SpikeError("decode_stalled")
            val decodeStarted = now()
            try {
                if (!inputDone) {
                    val input = codec.dequeueInputBuffer(10_000)
                    if (input >= 0) {
                        val size = extractor.readSampleData(codec.getInputBuffer(input)!!, 0)
                        if (size < 0) {
                            codec.queueInputBuffer(input, 0, 0, 0, MediaCodec.BUFFER_FLAG_END_OF_STREAM)
                            inputDone = true
                        } else {
                            codec.queueInputBuffer(input, 0, size, extractor.sampleTime, 0)
                            extractor.advance()
                        }
                        progress = now()
                    }
                }
                val output = codec.dequeueOutputBuffer(info, 10_000)
                if (output < 0) {
                    run.timings.decodeMs += now() - decodeStarted
                    continue
                }
                progress = now()
                val last = info.flags and MediaCodec.BUFFER_FLAG_END_OF_STREAM != 0
                if (info.size > 0) {
                    val image = codec.getOutputImage(output)
                    if (image == null) {
                        codec.releaseOutputBuffer(output, false)
                        throw SpikeError("decode_failed", "no image")
                    }
                    run.timings.decodeMs += now() - decodeStarted
                    val converted = now()
                    val bitmap = try {
                        convert(image, run, codec.outputFormat)
                    } finally { // the buffer goes back even when the conversion fails
                        try {
                            image.close()
                        } finally {
                            codec.releaseOutputBuffer(output, false)
                        }
                    }
                    run.timings.preprocessMs += now() - converted
                    record(run, bitmap, Math.round(info.presentationTimeUs / 1000.0))
                    if (cancelled.get()) throw SpikeError("cancelled") // late result is dropped
                } else {
                    codec.releaseOutputBuffer(output, false)
                }
                if (last) return
            } catch (error: MediaCodec.CodecException) {
                throw SpikeError("decode_failed", error.diagnosticInfo)
            } catch (error: IllegalStateException) {
                // A decoder that hits an error it cannot report releases itself (seen with 10-bit HEVC).
                throw SpikeError("decode_failed", "decoder stopped")
            }
        }
    }

    private fun convert(image: Image, run: Run, format: MediaFormat): Bitmap {
        // The converter reads 8-bit planes; a 10-bit (P010) buffer would turn into noise.
        if (image.format != ImageFormat.YUV_420_888 || image.planes[0].pixelStride != 1) {
            throw SpikeError("unsupported_pixel_format", "format ${image.format}")
        }
        val crop = image.cropRect
        val converter = run.converter ?: YuvConverter(crop.width(), crop.height(), run.rotation, format).also {
            run.converter = it
            run.codedWidth = crop.width()
            run.codedHeight = crop.height()
        }
        return converter.upright(image)
    }

    private fun record(run: Run, bitmap: Bitmap, sourcePts: Long) {
        val index = run.frames.length()
        val frame = JSONObject().put("index", index).put("source_pts_ms", sourcePts)
        run.onFrame(index)
        val origin = run.origin ?: sourcePts.also { run.origin = it }
        val pts = sourcePts - origin
        if (pts >= MAX_DURATION_MS) throw SpikeError("clip_too_long") // it would end past the limit
        val previous = run.previous
        if (pts < 0 || (previous != null && pts <= previous)) {
            run.frames.put(
                frame.put("pts_ms", JSONObject.NULL).put("status", "bad_timestamp")
                    .put("poses_detected", JSONObject.NULL),
            )
            return
        }
        run.lastGap = if (previous == null) 0 else pts - previous
        run.previous = pts
        run.lastPts = pts
        frame.put("pts_ms", pts)
        run.checkpoint("inference")
        val started = now()
        val result = try {
            run.landmarker.detectForVideo(BitmapImageBuilder(bitmap).build(), pts)
        } catch (error: RuntimeException) {
            throw SpikeError("inference_failed", error.javaClass.simpleName)
        }
        val elapsed = now() - started
        run.checkpoint("inferred") // a result that arrives after a cancellation is dropped
        run.timings.inferenceMs += elapsed
        run.timings.inferenceEachMs.add(elapsed)
        val poses = result.landmarks()
        if (poses.size == 1) {
            val rows = JSONArray()
            val unusable = LinkedHashMap<String, JSONArray>()
            poses[0].forEachIndexed { position, point ->
                val values = floatArrayOf(
                    point.x(), point.y(), point.z(),
                    point.visibility().orElse(0f), point.presence().orElse(0f),
                )
                val row = JSONArray()
                values.forEach { row.put(if (it.isFinite()) Math.round(it * 1e5) / 1e5 else JSONObject.NULL) }
                rows.put(row)
                reason(values)?.let { unusable.getOrPut(it) { JSONArray() }.put(position) }
            }
            frame.put("status", "pose").put("poses_detected", 1).put("landmarks", rows)
            if (unusable.isNotEmpty()) frame.put("unusable", JSONObject(unusable as Map<*, *>))
        } else {
            frame.put("status", if (poses.isEmpty()) "no_pose" else "multiple_people")
                .put("poses_detected", poses.size)
        }
        run.frames.put(frame)
        if (index % 30 == 0) run.timings.pssPeakKb = maxOf(run.timings.pssPeakKb, Debug.getPss())
    }

    private fun reason(v: FloatArray): String? = when {
        v.any { !it.isFinite() } -> "non_finite"
        v[4] < MIN_PRESENCE -> "low_presence"
        v[3] < MIN_VISIBILITY -> "low_visibility"
        v[0] < -EDGE_MARGIN || v[0] > 1 + EDGE_MARGIN || v[1] < -EDGE_MARGIN || v[1] > 1 + EDGE_MARGIN ->
            "out_of_frame"
        else -> null
    }

    private fun sequence(run: Run, spec: JSONObject, clipId: String, mime: String, codecName: String): JSONObject {
        var one = 0
        var none = 0
        var several = 0
        var untimed = 0
        for (i in 0 until run.frames.length()) {
            when (run.frames.getJSONObject(i).getString("status")) {
                "pose" -> one++
                "no_pose" -> none++
                "multiple_people" -> several++
                else -> untimed++
            }
        }
        val turned = run.rotation == 90 || run.rotation == 270
        return JSONObject()
            .put("schema_version", 1)
            .put("clip_id", clipId)
            .put("role", "single")
            .put("source", "android_native")
            .put(
                "model",
                JSONObject()
                    .put("model_id", spec.getString("model_id"))
                    .put("variant", spec.getString("variant"))
                    .put("version", spec.getString("version"))
                    .put("sha256", spec.getString("sha256"))
                    .put("runtime", "mediapipe-tasks-android")
                    .put("runtime_version", "1.4.0"),
            )
            .put(
                "decoder",
                JSONObject()
                    .put("name", "android-mediacodec")
                    .put("version", "api${Build.VERSION.SDK_INT} $codecName")
                    .put("codec", mapOf("video/avc" to "h264", "video/hevc" to "hevc")[mime] ?: mime)
                    .put("rotation_degrees", run.rotation)
                    .put("coded_width", run.codedWidth)
                    .put("coded_height", run.codedHeight),
            )
            .put(
                "thresholds",
                JSONObject()
                    .put("version", 1)
                    .put("min_visibility", 0.5)
                    .put("min_presence", 0.5)
                    .put("edge_margin", 0.02)
                    .put("source", "MediaPipe's default confidence of 0.5; experimental, not validated on ARTY data"),
            )
            .put("coordinate_space", "display_normalized")
            .put("landmark_set", "mediapipe_pose_33")
            .put("num_poses", NUM_POSES)
            .put("display_width", if (turned) run.codedHeight else run.codedWidth)
            .put("display_height", if (turned) run.codedWidth else run.codedHeight)
            .put("start_source_pts_ms", run.origin ?: JSONObject.NULL)
            .put("duration_ms", run.lastPts)
            .put("frames", run.frames)
            .put(
                "coverage",
                JSONObject()
                    .put("frames_decoded", run.frames.length())
                    .put("frames_analyzed", one + none + several)
                    .put("frames_with_one_pose", one)
                    .put("frames_no_pose", none)
                    .put("frames_multiple_people", several)
                    .put("frames_without_usable_timestamp", untimed)
                    .put("sampling", "all_frames")
                    .put("pose_ratio", Math.round(one * 1e4 / run.frames.length()) / 1e4),
            )
    }
}

/**
 * YUV_420_888 (cropped) to an upright ARGB bitmap, rotated clockwise exactly once. Colour standard
 * and range follow the decoder's output format; BT.601 limited when it says nothing (as FFmpeg).
 */
private class YuvConverter(
    private val width: Int,
    private val height: Int,
    private val rotation: Int,
    format: MediaFormat,
) {
    private val turned = rotation == 90 || rotation == 270
    private val outWidth = if (turned) height else width
    private val outHeight = if (turned) width else height
    private val pixels = IntArray(width * height)
    private val bitmap = Bitmap.createBitmap(outWidth, outHeight, Bitmap.Config.ARGB_8888)
    private val full = format.containsKey(MediaFormat.KEY_COLOR_RANGE) &&
        format.getInteger(MediaFormat.KEY_COLOR_RANGE) == MediaFormat.COLOR_RANGE_FULL
    private val bt709 = format.containsKey(MediaFormat.KEY_COLOR_STANDARD) &&
        format.getInteger(MediaFormat.KEY_COLOR_STANDARD) == MediaFormat.COLOR_STANDARD_BT709
    private var planes = Array(3) { ByteArray(0) }

    fun upright(image: Image): Bitmap {
        val crop = image.cropRect
        val source = image.planes
        for (i in 0..2) {
            val buffer = source[i].buffer
            if (planes[i].size != buffer.remaining()) planes[i] = ByteArray(buffer.remaining())
            buffer.get(planes[i])
        }
        val (yData, uData, vData) = Triple(planes[0], planes[1], planes[2])
        val yRow = source[0].rowStride
        val yStep = source[0].pixelStride
        val cRow = source[1].rowStride
        val cStep = source[1].pixelStride
        val yScale = if (full) 256 else 298
        val yOffset = if (full) 0 else 16
        val (rv, gu, gv, bu) = when {
            full -> listOf(359, 88, 183, 454)
            bt709 -> listOf(459, 55, 136, 541)
            else -> listOf(409, 100, 208, 516)
        }
        for (row in 0 until height) {
            val lumaLine = (row + crop.top) * yRow + crop.left * yStep
            val chromaLine = ((row + crop.top) shr 1) * cRow
            for (column in 0 until width) {
                val c = ((yData[lumaLine + column * yStep].toInt() and 0xff) - yOffset) * yScale + 128
                val chroma = chromaLine + ((column + crop.left) shr 1) * cStep
                val d = (uData[chroma].toInt() and 0xff) - 128
                val e = (vData[chroma].toInt() and 0xff) - 128
                val r = ((c + rv * e) shr 8).coerceIn(0, 255)
                val g = ((c - gu * d - gv * e) shr 8).coerceIn(0, 255)
                val b = ((c + bu * d) shr 8).coerceIn(0, 255)
                val target = when (rotation) {
                    90 -> column * outWidth + (height - 1 - row)
                    180 -> (height - 1 - row) * outWidth + (width - 1 - column)
                    270 -> (width - 1 - column) * outWidth + row
                    else -> row * outWidth + column
                }
                pixels[target] = -0x1000000 or (r shl 16) or (g shl 8) or b
            }
        }
        bitmap.setPixels(pixels, 0, outWidth, 0, 0, outWidth, outHeight)
        return bitmap
    }
}
