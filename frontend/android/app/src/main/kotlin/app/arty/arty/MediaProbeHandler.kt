package app.arty.arty

import android.graphics.Bitmap
import android.media.MediaCodecInfo
import android.media.MediaCodecList
import android.media.MediaExtractor
import android.media.MediaFormat
import android.media.MediaMetadataRetriever
import android.os.Build
import android.os.Handler
import android.os.Looper
import java.io.File
import java.io.FileOutputStream
import java.io.IOException
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.RejectedExecutionException
import java.util.concurrent.ThreadPoolExecutor
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import kotlin.math.ceil
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

/**
 * SPEC-002 on-device probe. Reads container, tracks and decoder support with the platform media
 * APIs and writes one small JPEG thumbnail. Only paths and small values go back to Dart.
 *
 * Work runs on one background thread (one clip at a time, so two 100 MB clips are never decoded
 * together) and the reply is posted to the main thread. Nothing here logs a path or a file name.
 *
 * Every task has an id chosen by Dart and can be cancelled by it:
 *  - a task still waiting for the worker is dropped at once and answers `cancelled`;
 *  - a running task checks the flag before each frame it reads, before it writes the thumbnail and
 *    before it returns, so after `cancel` it reads at most the frame that is already in flight
 *    (the platform offers no way to interrupt `getScaledFrameAtTime`);
 *  - a cancelled task never returns a result, and a late cancel for a finished task or an unknown
 *    id does nothing, so it cannot touch a newer task.
 * When the engine detaches, `close()` cancels everything and shuts the executor down.
 */
class MediaProbeHandler : MediaProbeHostApi {
    private val worker = ThreadPoolExecutor(
        1, 1, 0L, TimeUnit.MILLISECONDS, LinkedBlockingQueue<Runnable>(),
    )
    private val main = Handler(Looper.getMainLooper())
    private val tasks = ConcurrentHashMap<String, Task>()

    @Volatile
    private var closed = false

    private class Task {
        val cancelled = AtomicBoolean(false)

        /** Claimed by whoever gets to act first: the worker (starts the task) or `cancel` (drops it). */
        val started = AtomicBoolean(false)
        val replied = AtomicBoolean(false)

        @Volatile
        var replyCancelled: (() -> Unit)? = null
    }

    /** What a running task may ask: has the owner withdrawn me? */
    class Cancellation internal constructor(private val flag: AtomicBoolean) {
        val isCancelled: Boolean get() = flag.get()
    }

    override fun probe(
        taskId: String,
        path: String,
        thumbnailDirectory: String,
        thumbnailName: String,
        thumbnailMaxEdge: Long,
        maxSizeBytes: Long,
        callback: (Result<NativeProbeResult>) -> Unit,
    ) {
        submit(
            taskId,
            cancelledResult = { NativeProbeResult(cancelled = true) },
            // Never let a native failure leave Dart waiting. The class name is enough to diagnose;
            // the message could contain the path.
            failedResult = { NativeProbeResult(failure = NativeProbeFailure.CORRUPT_FILE) },
            work = { cancel ->
                probeFile(
                    path, File(thumbnailDirectory), thumbnailName, thumbnailMaxEdge.toInt(),
                    maxSizeBytes, cancel,
                )
            },
            callback = callback,
        )
    }

    override fun measureBrightness(
        taskId: String,
        path: String,
        sampleCount: Long,
        callback: (Result<NativeBrightnessResult>) -> Unit,
    ) {
        submit(
            taskId,
            cancelledResult = { NativeBrightnessResult(meanLuma = null, sampledFrames = 0, cancelled = true) },
            failedResult = { NativeBrightnessResult(meanLuma = null, sampledFrames = 0) },
            work = { cancel -> brightness(path, sampleCount.toInt().coerceIn(1, 12), cancel) },
            callback = callback,
        )
    }

    override fun cancel(taskId: String) {
        val task = tasks[taskId] ?: return
        task.cancelled.set(true)
        // Still waiting for the worker: answer now, the worker will skip it.
        if (task.started.compareAndSet(false, true)) task.replyCancelled?.invoke()
    }

    /** Engine detached or activity destroyed: nobody is listening any more. */
    fun close() {
        closed = true
        for (task in tasks.values) task.cancelled.set(true)
        tasks.clear()
        worker.shutdownNow()
    }

    private fun <T : Any> submit(
        taskId: String,
        cancelledResult: () -> T,
        failedResult: () -> T,
        work: (Cancellation) -> T,
        callback: (Result<T>) -> Unit,
    ) {
        if (closed) return
        val task = Task()
        tasks.put(taskId, task)?.cancelled?.set(true) // an id is never reused; be safe anyway
        val reply: (T) -> Unit = { value ->
            if (task.replied.compareAndSet(false, true)) {
                tasks.remove(taskId, task)
                if (!closed) main.post { if (!closed) callback(Result.success(value)) }
            }
        }
        task.replyCancelled = { reply(cancelledResult()) }
        try {
            worker.execute {
                if (!task.started.compareAndSet(false, true)) return@execute // dropped by cancel
                val result = if (task.cancelled.get()) {
                    cancelledResult()
                } else {
                    try {
                        work(Cancellation(task.cancelled))
                    } catch (e: Throwable) {
                        failedResult()
                    }
                }
                reply(result)
            }
        } catch (e: RejectedExecutionException) {
            reply(failedResult())
        }
    }

    private fun probeFile(
        path: String,
        thumbDir: File,
        thumbName: String,
        maxEdge: Int,
        maxSizeBytes: Long,
        cancel: Cancellation,
    ): NativeProbeResult {
        if (cancel.isCancelled) return NativeProbeResult(cancelled = true)
        val file = File(path)
        if (!file.isFile || !file.canRead()) {
            return NativeProbeResult(failure = NativeProbeFailure.ACCESS_DENIED)
        }
        val size = file.length()
        if (size == 0L) return NativeProbeResult(sizeBytes = 0)
        // The size is checked again here, on the real file: the copy may have changed since Dart saw it.
        // An oversized file is never opened, decoded or thumbnailed.
        if (size > maxSizeBytes) {
            return NativeProbeResult(failure = NativeProbeFailure.SIZE_EXCEEDED, sizeBytes = size)
        }
        val brand = sniffBrand(file)

        val extractor = MediaExtractor()
        var videoFormat: MediaFormat? = null
        var hasAudio = false
        try {
            extractor.setDataSource(path)
            for (i in 0 until extractor.trackCount) {
                val format = extractor.getTrackFormat(i)
                val mime = format.getString(MediaFormat.KEY_MIME) ?: continue
                if (mime.startsWith("video/") && videoFormat == null) videoFormat = format
                if (mime.startsWith("audio/")) hasAudio = true
            }
        } catch (e: IOException) {
            return NativeProbeResult(
                failure = if (brand != null) NativeProbeFailure.CORRUPT_FILE else NativeProbeFailure.NOT_AVIDEO,
                sizeBytes = size,
            )
        } catch (e: RuntimeException) {
            return NativeProbeResult(
                failure = if (brand != null) NativeProbeFailure.CORRUPT_FILE else NativeProbeFailure.NOT_AVIDEO,
                sizeBytes = size,
            )
        } finally {
            extractor.release()
        }

        if (videoFormat == null && !hasAudio) {
            // The container opened but holds no readable track: cut off or damaged, not "audio only".
            return NativeProbeResult(
                failure = if (brand != null) NativeProbeFailure.CORRUPT_FILE else NativeProbeFailure.NOT_AVIDEO,
                sizeBytes = size,
            )
        }

        if (cancel.isCancelled) return NativeProbeResult(cancelled = true)
        val container = containerName(brand, path)
        val format = videoFormat
            ?: return NativeProbeResult(
                sizeBytes = size,
                container = container,
                hasVideoTrack = false,
                hasAudioTrack = hasAudio,
                durationMs = containerDurationMs(path),
            )

        val mime = format.getString(MediaFormat.KEY_MIME)!!
        val width = intOrNull(format, MediaFormat.KEY_WIDTH)
        val height = intOrNull(format, MediaFormat.KEY_HEIGHT)
        val rotation = intOrNull(format, MediaFormat.KEY_ROTATION) ?: 0
        // Round the duration up to the next millisecond: never let a clip longer than the limit
        // pass because of the rounding direction.
        val durationMs = if (format.containsKey(MediaFormat.KEY_DURATION)) {
            ceil(format.getLong(MediaFormat.KEY_DURATION) / 1000.0).toLong()
        } else {
            containerDurationMs(path)
        }
        val retriever = MediaMetadataRetriever()
        var frameRate: Double? = null
        var thumb: Triple<String, Int, Int>? = null
        try {
            retriever.setDataSource(path)
            frameRate = averageFrameRate(retriever, durationMs, format)
            if (!cancel.isCancelled) {
                thumb = writeThumbnail(
                    retriever, durationMs, width, height, rotation, thumbDir, thumbName, maxEdge, cancel,
                )
            }
        } catch (e: RuntimeException) {
            // A readable header with an unreadable body: report what is known, no thumbnail.
        } finally {
            retriever.release()
        }

        if (cancel.isCancelled) {
            // Cancelled after the thumbnail was written: nobody will ever own it, so it goes now.
            thumb?.let { File(it.first).delete() }
            return NativeProbeResult(cancelled = true)
        }

        return NativeProbeResult(
            sizeBytes = size,
            durationMs = durationMs,
            container = container,
            videoCodec = codecName(mime),
            width = width?.toLong(),
            height = height?.toLong(),
            rotationDegrees = rotation.toLong(),
            frameRate = frameRate,
            hasVideoTrack = true,
            hasAudioTrack = hasAudio,
            bitDepth = bitDepth(mime, format)?.toLong(),
            decodeSupport = decodeSupport(mime, format),
            thumbnailPath = thumb?.first,
            thumbnailWidth = thumb?.second?.toLong(),
            thumbnailHeight = thumb?.third?.toLong(),
        )
    }

    private fun intOrNull(format: MediaFormat, key: String): Int? =
        if (format.containsKey(key)) format.getInteger(key) else null

    /** The `ftyp` major brand of an MP4/MOV, or null when the file does not start like one. */
    private fun sniffBrand(file: File): String? = try {
        file.inputStream().use { input ->
            val head = ByteArray(12)
            val read = input.read(head)
            if (read == 12 && String(head, 4, 4, Charsets.ISO_8859_1) == "ftyp") {
                String(head, 8, 4, Charsets.ISO_8859_1)
            } else {
                null
            }
        }
    } catch (e: IOException) {
        null
    }

    private companion object {
        val MP4_BRANDS = setOf(
            "isom", "iso2", "iso3", "iso4", "iso5", "iso6", "mp41", "mp42", "avc1", "mmp4",
            "m4v ", "dash", "f4v ",
        )
    }

    private fun containerName(brand: String?, path: String): String? = when {
        brand == "qt  " -> "mov"
        // Only brands that are MP4 in practice. 3GP, HEIF and other ISO-BMFF files keep their own
        // name so that they are rejected as an unsupported container, not passed off as MP4.
        brand != null -> if (brand.lowercase() in MP4_BRANDS) "mp4" else brand.trim().lowercase()
        else -> {
            val r = MediaMetadataRetriever()
            try {
                r.setDataSource(path)
                val mime = r.extractMetadata(MediaMetadataRetriever.METADATA_KEY_MIMETYPE)
                when {
                    mime == null -> null
                    mime.contains("quicktime") -> "mov"
                    mime.endsWith("/mp4") -> "mp4"
                    else -> mime.substringAfter('/')
                }
            } catch (e: RuntimeException) {
                null
            } finally {
                r.release()
            }
        }
    }

    private fun containerDurationMs(path: String): Long? {
        val r = MediaMetadataRetriever()
        return try {
            r.setDataSource(path)
            r.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION)?.toLongOrNull()
        } catch (e: RuntimeException) {
            null
        } finally {
            r.release()
        }
    }

    private fun codecName(mime: String): String = when (mime) {
        MediaFormat.MIMETYPE_VIDEO_AVC -> "h264"
        MediaFormat.MIMETYPE_VIDEO_HEVC -> "hevc"
        MediaFormat.MIMETYPE_VIDEO_VP9 -> "vp9"
        MediaFormat.MIMETYPE_VIDEO_VP8 -> "vp8"
        MediaFormat.MIMETYPE_VIDEO_AV1 -> "av1"
        MediaFormat.MIMETYPE_VIDEO_MPEG4 -> "mpeg4"
        else -> mime.substringAfter('/')
    }

    /** Average frames per second: frame count over duration when the platform has the count. */
    private fun averageFrameRate(
        retriever: MediaMetadataRetriever,
        durationMs: Long?,
        format: MediaFormat,
    ): Double? {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P && durationMs != null && durationMs > 0) {
            val count = retriever
                .extractMetadata(MediaMetadataRetriever.METADATA_KEY_VIDEO_FRAME_COUNT)
                ?.toLongOrNull()
            if (count != null && count > 0) {
                return (count * 1000.0 / durationMs * 1000).roundToInt() / 1000.0
            }
        }
        val declared = if (format.containsKey(MediaFormat.KEY_FRAME_RATE)) {
            try {
                format.getInteger(MediaFormat.KEY_FRAME_RATE).toDouble()
            } catch (e: ClassCastException) {
                format.getFloat(MediaFormat.KEY_FRAME_RATE).toDouble()
            }
        } else {
            null
        }
        return declared?.takeIf { it > 0 }
    }

    private fun bitDepth(mime: String, format: MediaFormat): Int? {
        if (!format.containsKey(MediaFormat.KEY_PROFILE)) return null
        val profile = format.getInteger(MediaFormat.KEY_PROFILE)
        return when (mime) {
            MediaFormat.MIMETYPE_VIDEO_HEVC -> when (profile) {
                MediaCodecInfo.CodecProfileLevel.HEVCProfileMain10,
                MediaCodecInfo.CodecProfileLevel.HEVCProfileMain10HDR10,
                MediaCodecInfo.CodecProfileLevel.HEVCProfileMain10HDR10Plus -> 10
                MediaCodecInfo.CodecProfileLevel.HEVCProfileMain -> 8
                else -> null
            }
            MediaFormat.MIMETYPE_VIDEO_AVC -> when (profile) {
                MediaCodecInfo.CodecProfileLevel.AVCProfileHigh10 -> 10
                MediaCodecInfo.CodecProfileLevel.AVCProfileBaseline,
                MediaCodecInfo.CodecProfileLevel.AVCProfileMain,
                MediaCodecInfo.CodecProfileLevel.AVCProfileHigh -> 8
                else -> null
            }
            else -> null
        }
    }

    /** Codec, size and profile only: what decides whether a decoder can play the stream. */
    private fun minimalFormat(mime: String, format: MediaFormat): MediaFormat {
        val minimal = MediaFormat.createVideoFormat(
            mime,
            format.getInteger(MediaFormat.KEY_WIDTH),
            format.getInteger(MediaFormat.KEY_HEIGHT),
        )
        if (format.containsKey(MediaFormat.KEY_PROFILE)) {
            minimal.setInteger(MediaFormat.KEY_PROFILE, format.getInteger(MediaFormat.KEY_PROFILE))
        }
        return minimal
    }

    /** Does a decoder on this device accept this exact video format? */
    private fun decodeSupport(mime: String, format: MediaFormat): NativeDecodeSupport {
        return try {
            val infos = MediaCodecList(MediaCodecList.REGULAR_CODECS).codecInfos
            for (info in infos) {
                if (info.isEncoder || !info.supportedTypes.any { it.equals(mime, true) }) continue
                val caps = info.getCapabilitiesForType(mime)
                if (caps.isFormatSupported(format)) return NativeDecodeSupport.SUPPORTED
                // The extractor format carries extras (frame rate, bitrate, max input size) that a
                // decoder may refuse although it plays the clip. For 8-bit video, retry with only
                // what decides decodability: codec, size and profile.
                if (bitDepth(mime, format) == 8 && caps.isFormatSupported(minimalFormat(mime, format))) {
                    return NativeDecodeSupport.SUPPORTED
                }
            }
            NativeDecodeSupport.UNSUPPORTED
        } catch (e: RuntimeException) {
            NativeDecodeSupport.UNKNOWN
        }
    }

    private fun writeThumbnail(
        retriever: MediaMetadataRetriever,
        durationMs: Long?,
        width: Int?,
        height: Int?,
        rotation: Int,
        dir: File,
        name: String,
        maxEdge: Int,
        cancel: Cancellation,
    ): Triple<String, Int, Int>? {
        if (width == null || height == null || cancel.isCancelled) return null
        val quarter = rotation == 90 || rotation == 270
        val displayW = if (quarter) height else width
        val displayH = if (quarter) width else height
        val scale = min(1.0, maxEdge.toDouble() / max(displayW, displayH))
        val targetW = max(1, (displayW * scale).roundToInt())
        val targetH = max(1, (displayH * scale).roundToInt())
        val atUs = min(1_000_000L, ((durationMs ?: 0L) * 1000L) / 2)
        val bitmap: Bitmap = frameAt(retriever, atUs, targetW, targetH) ?: return null
        return try {
            if (cancel.isCancelled) return null
            if (!dir.isDirectory && !dir.mkdirs()) return null
            val out = File(dir, "$name.jpg")
            FileOutputStream(out).use { bitmap.compress(Bitmap.CompressFormat.JPEG, 80, it) }
            Triple(out.absolutePath, bitmap.width, bitmap.height)
        } finally {
            bitmap.recycle()
        }
    }

    private fun frameAt(r: MediaMetadataRetriever, us: Long, w: Int, h: Int): Bitmap? {
        val option = MediaMetadataRetriever.OPTION_CLOSEST_SYNC
        return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O_MR1) {
            r.getScaledFrameAtTime(us, option, w, h)
        } else {
            val full = r.getFrameAtTime(us, option) ?: return null
            if (full.width <= w && full.height <= h) full else {
                val scaled = Bitmap.createScaledBitmap(full, w, h, true)
                if (scaled !== full) full.recycle()
                scaled
            }
        }
    }

    /** Mean BT.601 luma (0..1) over frames spread across the clip, each scaled to ~64 px wide. */
    private fun brightness(path: String, samples: Int, cancel: Cancellation): NativeBrightnessResult {
        if (cancel.isCancelled) return NativeBrightnessResult(null, 0, cancelled = true)
        val file = File(path)
        if (!file.isFile || !file.canRead()) return NativeBrightnessResult(null, 0)
        val r = MediaMetadataRetriever()
        try {
            r.setDataSource(path)
            val durationUs = (r.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION)
                ?.toLongOrNull() ?: 0L) * 1000L
            var sum = 0.0
            var used = 0
            for (i in 0 until samples) {
                // Before every frame: after a cancel at most the frame already in flight is read.
                if (cancel.isCancelled) return NativeBrightnessResult(null, used.toLong(), cancelled = true)
                val at = if (durationUs > 0) durationUs * (2 * i + 1) / (2L * samples) else 0L
                val frame = frameAt(r, at, 64, 64) ?: continue
                try {
                    sum += meanLuma(frame)
                    used++
                } finally {
                    frame.recycle()
                }
            }
            if (cancel.isCancelled) return NativeBrightnessResult(null, used.toLong(), cancelled = true)
            return NativeBrightnessResult(if (used == 0) null else sum / used, used.toLong())
        } finally {
            r.release()
        }
    }

    private fun meanLuma(bitmap: Bitmap): Double {
        val w = bitmap.width
        val h = bitmap.height
        val pixels = IntArray(w * h)
        bitmap.getPixels(pixels, 0, w, 0, 0, w, h)
        var total = 0.0
        for (p in pixels) {
            val red = (p shr 16) and 0xFF
            val green = (p shr 8) and 0xFF
            val blue = p and 0xFF
            total += 0.299 * red + 0.587 * green + 0.114 * blue
        }
        return total / pixels.size / 255.0
    }
}
