package app.arty.posespike

import android.content.Context
import android.content.pm.ApplicationInfo
import android.graphics.Bitmap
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
import androidx.media3.container.NalUnitUtil
import com.google.mediapipe.framework.image.BitmapImageBuilder
import com.google.mediapipe.tasks.core.BaseOptions
import com.google.mediapipe.tasks.core.Delegate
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

/**
 * Wall-clock milliseconds and memory measured on this device; never estimated. Stage times are on
 * the calling thread; the codec decodes in another process at the same time.
 */
class Timings {
    var openMs = 0.0
    var modelInitMs = 0.0
    var decodeMs = 0.0
    var preprocessMs = 0.0
    val conversion = ConversionTimes()
    var inferenceMs = 0.0
    var landmarkMs = 0.0
    var serializeMs = 0.0
    var totalMs = 0.0
    val inferenceEachMs = ArrayList<Double>()
    var pssBeforeKb = 0L
    var pssPeakKb = 0L
    var pssAfterKb = 0L
    var javaHeapPeakKb = 0L
    var nativeHeapPeakKb = 0L
    var graphicsPeakKb = 0L
    var vmRssKb = 0L
    var vmHwmKb = 0L
    var gcCount = 0L
    var gcTimeMs = 0L
    var allocatedBytes = 0L
    var codecName = ""
    var expectedFrames: Int? = null
    var frames = 0
    var converterRequested = ""
    var converterUsed: String? = null
    var fallbackFrames = 0
    var chromaLayouts: List<String> = emptyList()
    var colorMatrix: String? = null
    var debuggable = false

    fun toJson(): JSONObject {
        val warm = inferenceEachMs.drop(1).sorted()
        val json = JSONObject()
            .put("open_ms", round2(openMs))
            .put("model_init_ms", round2(modelInitMs))
            .put("decode_ms", round2(decodeMs))
            .put("preprocess_ms", round2(preprocessMs))
            .put("copy_ms", round2(conversion.copyMs))
            .put("rotate_ms", round2(conversion.rotateMs))
            .put("convert_ms", round2(conversion.convertMs))
            .put("bitmap_ms", round2(conversion.bitmapMs))
            .put("inference_ms", round2(inferenceMs))
            .put("landmark_ms", round2(landmarkMs))
            .put("serialize_ms", round2(serializeMs))
            .put("total_ms", round2(totalMs))
            .put("first_inference_ms", inferenceEachMs.firstOrNull()?.let(::round2) ?: JSONObject.NULL)
            .put("warm_inference_median_ms", percentile(warm, 0.5)?.let(::round2) ?: JSONObject.NULL)
            .put("warm_inference_p95_ms", percentile(warm, 0.95)?.let(::round2) ?: JSONObject.NULL)
            .put("pss_before_kb", pssBeforeKb)
            .put("pss_peak_kb", pssPeakKb)
            .put("pss_after_kb", pssAfterKb)
            .put("java_heap_peak_kb", javaHeapPeakKb)
            .put("native_heap_peak_kb", nativeHeapPeakKb)
            .put("graphics_peak_kb", graphicsPeakKb)
            .put("vm_rss_kb", vmRssKb)
            .put("vm_hwm_kb", vmHwmKb)
            .put("gc_count", gcCount)
            .put("gc_time_ms", gcTimeMs)
            .put("allocated_bytes", allocatedBytes)
            .put("codec", codecName)
            .put("container_frame_count", expectedFrames ?: JSONObject.NULL)
            .put("frames", frames)
            .put("converter_requested", converterRequested)
            .put("converter_used", converterUsed ?: JSONObject.NULL)
            .put("converter_fallback_frames", fallbackFrames)
            .put("chroma_layouts", JSONArray(chromaLayouts))
            .put("color_matrix", colorMatrix ?: JSONObject.NULL)
            .put("debuggable", debuggable)
        if (converterUsed == "libyuv") {
            json.put("libyuv_version", Libyuv.version()).put("libyuv_cpu", Libyuv.cpu())
        }
        return json
    }

    private fun round2(value: Double) = Math.round(value * 100) / 100.0
}

/** Linear interpolation between the closest ranks of `ordered`, as the Python reference. */
internal fun percentile(ordered: List<Double>, share: Double): Double? {
    if (ordered.isEmpty()) return null
    val position = share * (ordered.size - 1)
    val low = position.toInt()
    val high = minOf(low + 1, ordered.size - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)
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

/**
 * Whether the MP4/QuickTime boxes declare a video track (a `hdlr` of type `vide`), readable or not:
 * MediaExtractor hides tracks of codecs it does not know (ProRes, Motion JPEG).
 */
private fun declaresVideo(video: File): Boolean = RandomAccessFile(video, "r").use { file ->
    val header = ByteArray(16)
    fun search(from: Long, to: Long): Boolean {
        var offset = from
        while (to - offset >= 8) {
            file.seek(offset)
            file.readFully(header, 0, 8)
            var length = ByteBuffer.wrap(header, 0, 4).int.toLong() and 0xffffffffL
            val type = String(header, 4, 4, Charsets.ISO_8859_1)
            var body = offset + 8
            if (length == 1L) {
                if (to - body < 8) return false
                file.readFully(header, 8, 8)
                length = ByteBuffer.wrap(header, 8, 8).long
                body += 8
            } else if (length == 0L) {
                length = to - offset
            }
            if (length < body - offset || length > to - offset) return false
            val end = offset + length
            if (type == "hdlr" && end - body >= 12) {
                file.seek(body + 8) // version and flags, then pre_defined (QuickTime: component type)
                file.readFully(header, 0, 4)
                if (String(header, 0, 4, Charsets.ISO_8859_1) == "vide") return true
            } else if (type in setOf("moov", "trak", "mdia") && search(body, end)) {
                return true
            }
            offset = end
        }
        return false
    }
    search(0, file.length())
}

/** A file the extractor cannot read: recognisably another container, or not a video at all. */
private fun unreadable(video: File, detail: String): SpikeError {
    val head = ByteArray(4)
    val other = video.inputStream().use { it.read(head) == 4 } &&
        (String(head, Charsets.ISO_8859_1) == "RIFF" || // AVI
            head.contentEquals(byteArrayOf(0x1A, 0x45, 0xDF.toByte(), 0xA3.toByte()))) // Matroska
    return SpikeError(if (other) "unsupported_container" else "not_a_video", detail)
}

/** A pixel aspect ratio stated as other than 1:1 (the Python reference refuses those too). */
private fun squarePixels(format: MediaFormat): Boolean {
    // MediaFormat.KEY_PIXEL_ASPECT_RATIO_WIDTH and _HEIGHT, named constants only from API 30.
    val width = if (format.containsKey("sar-width")) format.getInteger("sar-width") else 0
    val height = if (format.containsKey("sar-height")) format.getInteger("sar-height") else 0
    return width <= 0 || height <= 0 || width == height
}

/** What the sequence parameter set says about the pictures; square 8-bit SDR when it says nothing. */
private class StreamInfo(
    val aspect: Float = 1f,
    val bitDepth: Int = 8,
    val colorTransfer: Int = -1,
    val colorStandard: Int = -1,
)

/**
 * From the H.264 or HEVC sequence parameter set (VUI): MediaExtractor reports only the MP4 `pasp`
 * box for the aspect ratio, and the emulator's decoder neither.
 */
private fun streamInfo(format: MediaFormat, mime: String): StreamInfo {
    val csd = format.getByteBuffer("csd-0") ?: return StreamInfo()
    val data = ByteArray(csd.remaining()).also { csd.duplicate().get(it) }
    var i = 0
    while (i + 3 < data.size) {
        if (data[i].toInt() == 0 && data[i + 1].toInt() == 0 && data[i + 2].toInt() == 1) {
            val start = i + 3 // the NAL unit header
            val type = data[start].toInt()
            try {
                if (mime == MediaFormat.MIMETYPE_VIDEO_AVC && type and 0x1f == 7) {
                    val sps = NalUnitUtil.parseSpsNalUnit(data, start, data.size)
                    val depth = 8 + maxOf(sps.bitDepthLumaMinus8, sps.bitDepthChromaMinus8)
                    return StreamInfo(sps.pixelWidthHeightRatio, depth, sps.colorTransfer, sps.colorSpace)
                }
                if (mime == MediaFormat.MIMETYPE_VIDEO_HEVC && type shr 1 and 0x3f == 33) {
                    val sps = NalUnitUtil.parseH265SpsNalUnit(data, start, data.size, null)
                    val depth = 8 + maxOf(sps.bitDepthLumaMinus8, sps.bitDepthChromaMinus8)
                    return StreamInfo(sps.pixelWidthHeightRatio, depth, sps.colorTransfer, sps.colorSpace)
                }
            } catch (error: RuntimeException) {
                throw SpikeError("decode_failed", "unreadable parameter set")
            }
            i = start
        } else {
            i++
        }
    }
    return StreamInfo()
}

private fun now() = SystemClock.elapsedRealtimeNanos() / 1e6

private const val TAG = "pose_spike"

/**
 * Resource events for the lifecycle tests, called before a setup call and after a release. Whatever it
 * throws stands in for that call failing.
 */
fun interface Probe {
    fun at(event: String)
}

/** Cleanup steps are independent: one that fails must not keep the others from running. */
private inline fun quietly(step: String, block: () -> Unit) {
    try {
        block()
    } catch (error: Exception) {
        Log.w(TAG, "cleanup of $step failed: ${error.javaClass.simpleName}")
    }
}

private fun sampleMemory(timings: Timings) {
    val info = Debug.MemoryInfo()
    Debug.getMemoryInfo(info)
    fun stat(name: String) = info.getMemoryStat(name)?.toLongOrNull() ?: 0L
    timings.pssPeakKb = maxOf(timings.pssPeakKb, info.totalPss.toLong())
    timings.javaHeapPeakKb = maxOf(timings.javaHeapPeakKb, stat("summary.java-heap"))
    timings.nativeHeapPeakKb = maxOf(timings.nativeHeapPeakKb, stat("summary.native-heap"))
    timings.graphicsPeakKb = maxOf(timings.graphicsPeakKb, stat("summary.graphics"))
}

/** A `kB` line of /proc/self/status, for example VmHWM, the process's peak resident size. */
private fun statusKb(key: String): Long = File("/proc/self/status").useLines { lines ->
    lines.firstOrNull { it.startsWith("$key:") }?.split(Regex("\\s+"))?.getOrNull(1)?.toLongOrNull() ?: 0L
}

private fun runtimeStat(name: String): Long = Debug.getRuntimeStat(name)?.toLongOrNull() ?: 0L

/** An opened clip: checked, its video track selected and its decoder started. */
private class Source(
    val extractor: MediaExtractor,
    val codec: MediaCodec,
    val mime: String,
    val rotation: Int,
    val declaredUs: Long?,
    val frameCount: Int?,
    private val probe: Probe,
) : AutoCloseable {
    override fun close() {
        quietly("decoder stop") {
            codec.stop()
            probe.at("codec.stopped")
        }
        quietly("decoder release") {
            codec.release()
            probe.at("codec.released")
        }
        quietly("extractor") {
            extractor.release()
            probe.at("extractor.released")
        }
    }
}

/**
 * Opt-in settings of one experiment (PoseTrialTest); the defaults are the spike's own pipeline.
 * [xnnpack] or [threads] name MediaPipe's CPU options, null leaves its default. [eagerInput] gives
 * the decoder every sample it has room for without waiting, so that it works while the model runs.
 * [decoderName] asks for one decoder of the device instead of the platform's choice.
 */
class Trial(
    val gpu: Boolean = false,
    val xnnpack: Boolean? = null,
    val threads: Int? = null,
    val numPoses: Int = NUM_POSES,
    val eagerInput: Boolean = false,
    val decoderName: String? = null,
) {
    fun configure(base: BaseOptions.Builder) {
        if (gpu) {
            base.setDelegate(Delegate.GPU)
        } else if (xnnpack != null || threads != null) {
            val cpu = BaseOptions.DelegateOptions.CpuOptions.builder().setUseXnnpack(xnnpack ?: true)
            threads?.let { cpu.setNumThreads(it) }
            base.setDelegate(Delegate.CPU).setDelegateOptions(cpu.build())
        }
    }
}

/**
 * One clip at a time: decoder and model are created for it and always released. Frames are converted
 * one by one into the same buffers; nothing keeps the video in memory. [converterName] is "kotlin" or
 * "libyuv".
 */
class PoseExtractor(
    private val context: Context,
    private val registry: JSONObject,
    private val converterName: String = "kotlin",
    private val probe: Probe = Probe {},
    private val trial: Trial = Trial(),
) {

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
        val started = now()
        val deadline = started + timeoutMs
        val checkpoint: (String) -> Unit = { stage ->
            onStage(stage)
            if (cancelled.get()) throw SpikeError("cancelled")
            // Also after the last frame: a result ready past the deadline is not returned (P13-04).
            if (now() > deadline) throw SpikeError("timeout")
        }
        val timings = Timings()
        timings.converterRequested = converterName
        timings.debuggable = context.applicationInfo.flags and ApplicationInfo.FLAG_DEBUGGABLE != 0
        val gcCount = runtimeStat("art.gc.gc-count")
        val gcTime = runtimeStat("art.gc.gc-time")
        val allocated = runtimeStat("art.gc.bytes-allocated")
        sampleMemory(timings)
        timings.pssBeforeKb = timings.pssPeakKb
        checkpoint("open")
        val spec = modelSpec(variant)
        var source: Source? = null
        var landmarker: PoseLandmarker? = null
        var decoded: Run? = null // for the cleanup
        try {
            val opened = open(video).also { source = it }
            timings.expectedFrames = opened.frameCount
            timings.codecName = opened.codec.name
            timings.openMs = now() - started

            checkpoint("model_init")
            val initStarted = now()
            val model = createLandmarker(spec).also { landmarker = it }
            probe.at("model.created")
            timings.modelInitMs = now() - initStarted
            checkpoint("model_ready")

            val run = Run(opened.rotation, model, timings, onFrame, checkpoint).also { decoded = it }
            drain(opened, timings, cancelled, deadline, { image, matrix -> convert(image, matrix, run) }) {
                    bitmap, sourcePts ->
                record(run, bitmap, sourcePts)
            }
            if (run.frames.length() == 0) throw SpikeError("no_frames")
            if (opened.declaredUs == null) {
                // No declared length: the last frame lasts as long as the gap before it (as Python).
                val end = run.lastPts + run.lastGap
                if (end > MAX_DURATION_MS) throw SpikeError("clip_too_long")
                if (end <= 0) throw SpikeError("duration_invalid")
            }
            timings.totalMs = now() - started
            sampleMemory(timings)
            timings.vmRssKb = statusKb("VmRSS")
            timings.vmHwmKb = statusKb("VmHWM")
            timings.gcCount = runtimeStat("art.gc.gc-count") - gcCount
            timings.gcTimeMs = runtimeStat("art.gc.gc-time") - gcTime
            timings.allocatedBytes = runtimeStat("art.gc.bytes-allocated") - allocated
            timings.frames = run.frames.length()
            val used = run.converter
            timings.converterUsed = used?.implementation
            timings.fallbackFrames = used?.fallbackFrames ?: 0
            timings.chromaLayouts = used?.layouts?.toList().orEmpty()
            val serializeStarted = now()
            val sequence = sequence(run, spec, clipId, opened.mime, opened.codec.name)
            timings.serializeMs = now() - serializeStarted
            checkpoint("publish") // the completion point: after this the result exists
            return sequence to timings
        } finally {
            quietly("landmarker") {
                landmarker?.let {
                    it.close()
                    probe.at("model.released")
                }
            }
            quietly("bitmap") { decoded?.converter?.close() } // after the model that read it
            source?.close()
            val after = Debug.MemoryInfo()
            Debug.getMemoryInfo(after)
            timings.pssAfterKb = after.totalPss.toLong()
        }
    }

    /** Every decoded frame of [video] with the matrix its colours need; no pose model is loaded. */
    fun forEachFrame(video: File, onImage: (YuvPlanes, ColorMatrix, Int) -> Unit) {
        open(video).use { source ->
            drain(source, Timings(), AtomicBoolean(false), now() + 600_000, { image, matrix ->
                onImage(YuvPlanes.of(image), matrix, source.rotation)
            }) { _, _ -> }
        }
    }

    private fun open(video: File): Source {
        if (!video.isFile) throw SpikeError("file_missing")
        if (video.length() == 0L) throw SpikeError("file_empty")
        if (video.length() > MAX_SIZE_BYTES) throw SpikeError("file_too_large")

        val extractor = MediaExtractor()
        var codec: MediaCodec? = null
        try {
            probe.at("extractor.created")
            try {
                probe.at("extractor.open")
                extractor.setDataSource(video.path)
            } catch (error: IOException) {
                throw unreadable(video, error.javaClass.simpleName)
            }
            val unknownCodec = { SpikeError("decode_unsupported", "a video track the device cannot read") }
            if (extractor.trackCount == 0) {
                throw if (isMp4OrMov(video) && declaresVideo(video)) unknownCodec() else unreadable(video, "no readable track")
            }
            if (!isMp4OrMov(video)) throw SpikeError("unsupported_container")
            val track = (0 until extractor.trackCount).firstOrNull {
                extractor.getTrackFormat(it).getString(MediaFormat.KEY_MIME)?.startsWith("video/") == true
            } ?: throw if (declaresVideo(video)) unknownCodec() else SpikeError("no_video_track")
            if (isCutOff(video)) throw SpikeError("decode_failed", "the file is cut off")
            val source = metadata(video)
            val format = extractor.getTrackFormat(track)
            val mime = format.getString(MediaFormat.KEY_MIME)!!
            val stream = streamInfo(format, mime)
            if (!squarePixels(format) || stream.aspect != 1f) {
                throw SpikeError("unsupported_pixel_aspect", "track")
            }
            // The converters read 8-bit SDR pictures only: refused before a decoder or model is made.
            if (stream.bitDepth > 8) throw SpikeError("decode_unsupported", "$mime ${stream.bitDepth}-bit")
            val declaredTransfer = if (format.containsKey(MediaFormat.KEY_COLOR_TRANSFER)) {
                format.getInteger(MediaFormat.KEY_COLOR_TRANSFER)
            } else {
                stream.colorTransfer
            }
            if (isHdr(stream.colorTransfer) || isHdr(declaredTransfer)) {
                throw SpikeError("unsupported_pixel_format", "HDR transfer")
            }
            // Media3 names the standard by the primaries, with MediaFormat's own numbers.
            val declaredStandard = if (format.containsKey(MediaFormat.KEY_COLOR_STANDARD)) {
                format.getInteger(MediaFormat.KEY_COLOR_STANDARD)
            } else {
                stream.colorStandard
            }
            if (MediaFormat.COLOR_STANDARD_BT2020 in listOf(stream.colorStandard, declaredStandard)) {
                throw SpikeError("unsupported_pixel_format", "BT.2020 colours")
            }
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
            format.setInteger(
                MediaFormat.KEY_COLOR_FORMAT,
                MediaCodecInfo.CodecCapabilities.COLOR_FormatYUV420Flexible,
            )
            val decoder = try {
                probe.at("codec.create")
                trial.decoderName?.let(MediaCodec::createByCodecName) ?: MediaCodec.createDecoderByType(mime)
            } catch (error: Exception) {
                throw SpikeError("decode_unsupported", "$mime ${error.javaClass.simpleName}")
            }
            codec = decoder // released below even when configure or start fails
            probe.at("codec.created")
            try {
                probe.at("codec.configure")
                decoder.configure(format, null, null, 0) // no surface: frames are never rotated for us
                probe.at("codec.start")
                decoder.start()
            } catch (error: Exception) {
                throw SpikeError("decode_unsupported", "$mime ${error.javaClass.simpleName}")
            }
            return Source(extractor, decoder, mime, source.rotation, declaredUs, source.frames, probe)
        } catch (error: Throwable) {
            codec?.let {
                quietly("decoder release") {
                    it.release()
                    probe.at("codec.released")
                }
            }
            quietly("extractor") {
                extractor.release()
                probe.at("extractor.released")
            }
            throw error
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
            .setBaseOptions(BaseOptions.builder().setModelAssetBuffer(buffer).also(trial::configure).build())
            .setRunningMode(RunningMode.VIDEO)
            .setNumPoses(trial.numPoses)
            .build()
        return try {
            probe.at("model.create")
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

    /** What one decode pass keeps: counts, frame records and the converter with its buffers. */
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
        var converter: FrameConverter? = null
        var lastPts = 0L
        var lastGap = 0L // between the last two usable frame times
    }

    /**
     * Decodes every frame. [convert] reads each Image before its buffer goes back to the decoder;
     * [consume] then gets the result with the frame's time in milliseconds.
     */
    private fun <T : Any> drain(
        source: Source,
        timings: Timings,
        cancelled: AtomicBoolean,
        deadline: Double,
        convert: (Image, ColorMatrix) -> T,
        consume: (T, Long) -> Unit,
    ) {
        val extractor = source.extractor
        val codec = source.codec
        val info = MediaCodec.BufferInfo()
        var matrix: ColorMatrix? = null
        var inputDone = false
        var progress = now()
        while (true) {
            if (cancelled.get()) throw SpikeError("cancelled")
            if (now() > deadline) throw SpikeError("timeout")
            if (now() - progress > STALL_MS) throw SpikeError("decode_stalled")
            val decodeStarted = now()
            try {
                while (!inputDone) {
                    val input = codec.dequeueInputBuffer(if (trial.eagerInput) 0 else 10_000)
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
                    if (!trial.eagerInput || input < 0) break
                }
                val output = codec.dequeueOutputBuffer(info, 10_000)
                if (output < 0) {
                    if (output == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED) {
                        val format = codec.outputFormat
                        if (!squarePixels(format)) throw SpikeError("unsupported_pixel_aspect", "decoder output")
                        matrix = ColorMatrix.of(format)
                    }
                    timings.decodeMs += now() - decodeStarted
                    continue
                }
                progress = now()
                val last = info.flags and MediaCodec.BUFFER_FLAG_END_OF_STREAM != 0
                var picture: T? = null
                var converting = 0.0
                try {
                    probe.at("output.dequeued")
                    if (info.size > 0) {
                        probe.at("image.get")
                        val image = codec.getOutputImage(output) ?: throw SpikeError("decode_failed", "no image")
                        try {
                            probe.at("image.acquired")
                            timings.decodeMs += now() - decodeStarted
                            converting = now()
                            val colors = matrix ?: ColorMatrix.of(codec.outputFormat).also { matrix = it }
                            picture = try {
                                probe.at("convert")
                                convert(image, colors)
                            } catch (error: RuntimeException) {
                                throw SpikeError("convert_failed", error.javaClass.simpleName)
                            }
                        } finally { // a cleanup that fails must not replace the first error
                            quietly("image") {
                                image.close()
                                probe.at("image.closed")
                            }
                        }
                    }
                } finally { // the buffer goes back to the decoder whatever failed above
                    quietly("output buffer") {
                        codec.releaseOutputBuffer(output, false)
                        probe.at("output.released")
                    }
                }
                picture?.let {
                    timings.preprocessMs += now() - converting
                    consume(it, Math.round(info.presentationTimeUs / 1000.0))
                    if (cancelled.get()) throw SpikeError("cancelled") // late result is dropped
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

    private fun convert(image: Image, matrix: ColorMatrix, run: Run): Bitmap {
        val planes = YuvPlanes.of(image)
        val converter = run.converter ?: FrameConverter.create(
            converterName, planes.width, planes.height, run.rotation, run.timings.conversion,
        ).also { run.converter = it }
        // One picture size per clip: landmarks are normalised to it.
        if (planes.width != converter.width || planes.height != converter.height) {
            throw SpikeError("unsupported_size_change")
        }
        run.timings.colorMatrix = matrix.name
        return converter.upright(planes, matrix)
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
            probe.at("detect")
            run.landmarker.detectForVideo(BitmapImageBuilder(bitmap).build(), pts)
        } catch (error: RuntimeException) {
            throw SpikeError("inference_failed", error.javaClass.simpleName)
        }
        val elapsed = now() - started
        run.checkpoint("inferred") // a result that arrives after a cancellation is dropped
        run.timings.inferenceMs += elapsed
        run.timings.inferenceEachMs.add(elapsed)
        val landmarking = now()
        val poses = result.landmarks()
        if (poses.size == 1) {
            val rows = JSONArray()
            val unusable = LinkedHashMap<String, JSONArray>()
            val rest = LinkedHashMap<Int, Float>() // the height of each landmark without a reason
            poses[0].forEachIndexed { position, point ->
                val values = floatArrayOf(
                    point.x(), point.y(), point.z(),
                    point.visibility().orElse(0f), point.presence().orElse(0f),
                )
                val row = JSONArray()
                values.forEach { row.put(if (it.isFinite()) Math.round(it * 1e5) / 1e5 else JSONObject.NULL) }
                rows.put(row)
                val why = reason(values)
                if (why == null) {
                    rest[position] = values[1]
                } else {
                    unusable.getOrPut(why) { JSONArray() }.put(position)
                }
            }
            if (upsideDown(rest)) unusable["upside_down"] = JSONArray(rest.keys)
            frame.put("status", "pose").put("poses_detected", 1).put("landmarks", rows)
            if (unusable.isNotEmpty()) frame.put("unusable", JSONObject(unusable as Map<*, *>))
        } else {
            frame.put("status", if (poses.isEmpty()) "no_pose" else "multiple_people")
                .put("poses_detected", poses.size)
        }
        run.frames.put(frame)
        run.timings.landmarkMs += now() - landmarking
        if (index % 30 == 0) sampleMemory(run.timings)
    }

    private fun reason(v: FloatArray): String? = when {
        v.any { !it.isFinite() } -> "non_finite"
        v[4] < MIN_PRESENCE -> "low_presence"
        v[3] < MIN_VISIBILITY -> "low_visibility"
        v[0] < -EDGE_MARGIN || v[0] > 1 + EDGE_MARGIN || v[1] < -EDGE_MARGIN || v[1] > 1 + EDGE_MARGIN ->
            "out_of_frame"
        else -> null
    }

    /** Hips above the shoulders, as in extract.py (P17-19); y grows downwards. */
    private fun upsideDown(heights: Map<Int, Float>): Boolean {
        fun mean(left: Int, right: Int): Double? =
            listOfNotNull(heights[left], heights[right]).map { it.toDouble() }
                .takeIf { it.isNotEmpty() }?.average()
        val shoulders = mean(11, 12) ?: return false
        val hips = mean(23, 24) ?: return false
        return hips < shoulders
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
        val converter = run.converter!!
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
                    .put("coded_width", converter.width)
                    .put("coded_height", converter.height),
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
            .put("num_poses", trial.numPoses)
            .put("display_width", converter.outWidth)
            .put("display_height", converter.outHeight)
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
