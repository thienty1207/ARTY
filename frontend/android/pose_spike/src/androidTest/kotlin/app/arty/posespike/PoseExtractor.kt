package app.arty.posespike

import android.content.Context
import android.content.pm.ApplicationInfo
import android.graphics.Bitmap
import android.os.Build
import android.os.Debug
import android.os.SystemClock
import app.arty.pose.ClipReader
import app.arty.pose.ColorMatrix
import app.arty.pose.ConversionTimes
import app.arty.pose.Libyuv
import app.arty.pose.MAX_DURATION_MS
import app.arty.pose.NUM_POSES
import app.arty.pose.PoseModels
import app.arty.pose.Probe
import app.arty.pose.SpikeError
import app.arty.pose.UprightPictures
import app.arty.pose.YuvPlanes
import app.arty.pose.quietly
import app.arty.pose.toMilliseconds
import com.google.mediapipe.framework.image.BitmapImageBuilder
import com.google.mediapipe.tasks.core.BaseOptions
import com.google.mediapipe.tasks.core.Delegate
import com.google.mediapipe.tasks.vision.core.RunningMode
import com.google.mediapipe.tasks.vision.poselandmarker.PoseLandmarker
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.util.concurrent.atomic.AtomicBoolean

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

private const val MIN_VISIBILITY = 0.5f
private const val MIN_PRESENCE = 0.5f
private const val EDGE_MARGIN = 0.02f

private fun now() = SystemClock.elapsedRealtimeNanos() / 1e6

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

    private val models = PoseModels(context, registry, probe)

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
        val spec = models.spec(variant)
        var source: ClipReader? = null
        var landmarker: PoseLandmarker? = null
        var decoded: Run? = null // for the cleanup
        try {
            val opened = ClipReader.open(video, probe, trial.eagerInput, trial.decoderName).also { source = it }
            timings.expectedFrames = opened.frameCount
            timings.codecName = opened.decoderName
            timings.openMs = now() - started

            checkpoint("model_init")
            val initStarted = now()
            val model = models.create(spec, RunningMode.VIDEO, trial.numPoses, trial::configure)
                .also { landmarker = it }
            probe.at("model.created")
            timings.modelInitMs = now() - initStarted
            checkpoint("model_ready")

            val run = Run(opened.rotation, model, timings, onFrame, checkpoint).also { decoded = it }
            val guard = {
                if (cancelled.get()) throw SpikeError("cancelled")
                if (now() > deadline) throw SpikeError("timeout")
            }
            while (true) {
                val frame = opened.next(guard) { image, matrix ->
                    run.pictures.of(image, matrix).also { timings.colorMatrix = matrix.name }
                } ?: break
                record(run, frame.picture, toMilliseconds(frame.timeUs))
                if (cancelled.get()) throw SpikeError("cancelled") // late result is dropped
            }
            timings.decodeMs = opened.decodeMs
            timings.preprocessMs = opened.preprocessMs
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
            val used = run.pictures.converter
            timings.converterUsed = used?.implementation
            timings.fallbackFrames = used?.fallbackFrames ?: 0
            timings.chromaLayouts = used?.layouts?.toList().orEmpty()
            val serializeStarted = now()
            val sequence = sequence(run, spec, clipId, opened.mime, opened.decoderName)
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
            quietly("bitmap") { decoded?.pictures?.close() } // after the model that read it
            source?.close()
            val after = Debug.MemoryInfo()
            Debug.getMemoryInfo(after)
            timings.pssAfterKb = after.totalPss.toLong()
        }
    }

    /** Every decoded frame of [video] with the matrix its colours need; no pose model is loaded. */
    fun forEachFrame(video: File, onImage: (YuvPlanes, ColorMatrix, Int) -> Unit) {
        ClipReader.open(video, probe, trial.eagerInput, trial.decoderName).use { reader ->
            while (reader.next({}) { image, matrix -> onImage(YuvPlanes.of(image), matrix, reader.rotation) } != null) {
                // the callback has it
            }
        }
    }

    /** What one decode pass keeps: counts, frame records and the pictures with their buffers. */
    private inner class Run(
        val rotation: Int,
        val landmarker: PoseLandmarker,
        val timings: Timings,
        val onFrame: (Int) -> Unit,
        val checkpoint: (String) -> Unit,
    ) {
        val frames = JSONArray()
        var origin: Long? = null
        var previous: Long? = null
        val pictures = UprightPictures(converterName, rotation, timings.conversion)
        var lastPts = 0L
        var lastGap = 0L // between the last two usable frame times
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
        val converter = run.pictures.converter!!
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
