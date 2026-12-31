package app.arty.pose

import android.media.Image
import android.media.MediaCodec
import android.media.MediaCodecInfo
import android.media.MediaExtractor
import android.media.MediaFormat
import android.media.MediaMetadataRetriever
import android.os.Build
import android.os.SystemClock
import android.system.ErrnoException
import android.system.Os
import android.system.OsConstants
import android.util.Log
import androidx.media3.container.NalUnitUtil
import java.io.File
import java.io.IOException
import java.io.RandomAccessFile
import java.nio.ByteBuffer

/** What was proven at the place that failed, beyond the code; Dart's `ReadCause` has the same names. */
enum class ReadCause(val sentAs: String) {
    TEN_BIT("tenBit"),
    HDR_TRANSFER("hdrTransfer"),
    WIDE_COLOUR("wideColour"),
    CUT_OFF("cutOff"),
    DECODER_UNAVAILABLE("decoderUnavailable"),
    PERMISSION("permission"),
}

/**
 * Stable error codes, the same names as the Python reference where the case is the same. The detail
 * is for tests; only [code] and [proven] leave the module.
 */
class SpikeError(val code: String, detail: String = "", val proven: ReadCause? = null) :
    Exception(if (detail.isEmpty()) code else "$code: $detail")

private const val TAG = "arty_pose"

/**
 * Resource events for the lifecycle tests, called before a setup call and after a release. Whatever it
 * throws stands in for that call failing.
 */
fun interface Probe {
    fun at(event: String)
}

/** Cleanup steps are independent: one that fails must not keep the others from running. */
fun quietly(step: String, block: () -> Unit) {
    try {
        block()
    } catch (error: Exception) {
        Log.w(TAG, "cleanup of $step failed: ${error.javaClass.simpleName}")
    }
}

/** ADR-023: a clip may be exactly this long. */
const val MAX_DURATION_MS = 60_000L
private const val MAX_SIZE_BYTES = 100_000_000L
private const val MAX_FRAMES = 60 * 240 // as the Python reference: far above any phone frame rate
private const val MAX_PIXELS = 8192L * 4320 // 8K, the largest that phones record
private const val STALL_MS = 15_000L
private val MP4_BRANDS = setOf( // as MediaProbeHandler (S002)
    "isom", "iso2", "iso3", "iso4", "iso5", "iso6", "mp41", "mp42", "avc1", "mmp4",
    "m4v ", "dash", "f4v ",
)
private val QUICKTIME_FIRST_BOXES = setOf("moov", "mdat", "wide", "free", "skip", "pnot")

private val MEDIA_BOXES = setOf("moov", "mdat", "moof")
private val BOXES_AROUND_HANDLER = setOf("moov", "trak", "mdia") // one inside the other

/**
 * A media box that declares more bytes than the file holds: a partial copy or download, which
 * MediaExtractor reads partway without any error (as `is_cut_off` of the Python reference). [guard] is
 * asked at every box: a file can hold millions, and reading one costs far more than asking.
 */
private fun isCutOff(video: File, guard: () -> Unit): Boolean = RandomAccessFile(video, "r").use { file ->
    val size = file.length()
    val header = ByteArray(16)
    var offset = 0L
    while (size - offset >= 8) {
        guard()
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
 * MediaExtractor hides tracks of codecs it does not know (ProRes, Motion JPEG). [guard] as in [isCutOff].
 * Not deeper than a handler lies: boxes nested without end would exhaust the stack.
 */
private fun declaresVideo(video: File, guard: () -> Unit): Boolean = RandomAccessFile(video, "r").use { file ->
    val header = ByteArray(16)
    fun search(from: Long, to: Long, depth: Int): Boolean {
        var offset = from
        while (to - offset >= 8) {
            guard()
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
            } else if (depth < BOXES_AROUND_HANDLER.size && type in BOXES_AROUND_HANDLER &&
                search(body, end, depth + 1)
            ) {
                return true
            }
            offset = end
        }
        return false
    }
    search(0, file.length(), 0)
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

/** Before memory is asked for: what a file declares can be a gigabyte for each picture. */
internal fun checkPictureSize(width: Int, height: Int) {
    if (width.toLong() * height > MAX_PIXELS) throw SpikeError("decode_unsupported", "$width x $height pixels")
}

/** What the sequence parameter set says about the pictures; square 8-bit SDR when it says nothing. */
private class StreamInfo(
    val aspect: Float = 1f,
    val bitDepth: Int = 8,
    val colorTransfer: Int = -1,
    val colorStandard: Int = -1,
    val width: Int = 0,
    val height: Int = 0,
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
                    return StreamInfo(
                        sps.pixelWidthHeightRatio, depth, sps.colorTransfer, sps.colorSpace, sps.width, sps.height,
                    )
                }
                if (mime == MediaFormat.MIMETYPE_VIDEO_HEVC && type shr 1 and 0x3f == 33) {
                    val sps = NalUnitUtil.parseH265SpsNalUnit(data, start, data.size, null)
                    val depth = 8 + maxOf(sps.bitDepthLumaMinus8, sps.bitDepthChromaMinus8)
                    return StreamInfo(
                        sps.pixelWidthHeightRatio, depth, sps.colorTransfer, sps.colorSpace, sps.width, sps.height,
                    )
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

/** Half up, as the Python reference and Dart's `ClipTimeline`. */
fun toMilliseconds(timeUs: Long): Long = Math.round(timeUs / 1000.0)

/** The system itself says that ARTY may not read the file. */
private fun isDenied(video: File): Boolean = try {
    Os.close(Os.open(video.path, OsConstants.O_RDONLY, 0))
    false
} catch (error: ErrnoException) {
    error.errno == OsConstants.EACCES || error.errno == OsConstants.EPERM
}

/** The system says that it has no decoder to give now; the same clip may work later. */
private fun decoderTaken(error: Exception): ReadCause? = ReadCause.DECODER_UNAVAILABLE.takeIf {
    error is MediaCodec.CodecException && (error.isTransient || error.errorCode in listOf(
        MediaCodec.CodecException.ERROR_INSUFFICIENT_RESOURCE,
        MediaCodec.CodecException.ERROR_RECLAIMED,
    ))
}

private fun firstVideoTrack(extractor: MediaExtractor): Int? = (0 until extractor.trackCount).firstOrNull {
    extractor.getTrackFormat(it).getString(MediaFormat.KEY_MIME)?.startsWith("video/") == true
}

/**
 * The presentation time of every frame of [video] in the order they are shown, as the container
 * states them; nothing is decoded. A small file can declare millions: no more than [MAX_FRAMES] are
 * kept. [guard] throws to stop.
 */
fun sourceTimesUs(video: File, probe: Probe = Probe {}, guard: () -> Unit = {}): LongArray {
    val extractor = MediaExtractor()
    try {
        probe.at("extractor.created")
        extractor.setDataSource(video.path)
        extractor.selectTrack(firstVideoTrack(extractor) ?: throw SpikeError("no_video_track"))
        val times = ArrayList<Long>()
        while (extractor.sampleTrackIndex >= 0) {
            guard()
            if (times.size >= MAX_FRAMES) throw SpikeError("too_many_frames", "more than $MAX_FRAMES")
            times.add(extractor.sampleTime)
            if (!extractor.advance()) break
        }
        return times.toLongArray().apply { sort() }
    } catch (error: IOException) {
        throw SpikeError("not_a_video", error.javaClass.simpleName)
    } finally {
        quietly("extractor") {
            extractor.release()
            probe.at("extractor.released")
        }
    }
}

/** A decoded frame, converted, with the time the decoder gives it. */
class DecodedFrame<T : Any>(val picture: T, val timeUs: Long)

/**
 * An opened clip: checked, its video track selected and its decoder started. [next] decodes until the
 * next frame comes out, so whoever asks sets the pace. One thread uses it.
 */
class ClipReader private constructor(
    private val extractor: MediaExtractor,
    private val codec: MediaCodec,
    val mime: String,
    val rotation: Int,
    val declaredUs: Long?,
    val frameCount: Int?,
    private val eagerInput: Boolean,
    private val probe: Probe,
) : AutoCloseable {
    val decoderName: String = codec.name

    /** Wall-clock milliseconds so far on the calling thread. */
    var decodeMs = 0.0
        private set
    var preprocessMs = 0.0
        private set

    private val info = MediaCodec.BufferInfo()
    private var matrix: ColorMatrix? = null
    private var inputDone = false
    private var ended = false

    /**
     * Starts at the last sync frame from which the frame shown at [timeUs] can be decoded. Only
     * before the first [next]: the decoder has seen nothing yet.
     */
    fun startNear(timeUs: Long) {
        extractor.seekTo(timeUs, MediaExtractor.SEEK_TO_PREVIOUS_SYNC)
        // A frame stored after a sync frame but shown before it needs an earlier one: from the start.
        if (extractor.sampleTime > timeUs) extractor.seekTo(0, MediaExtractor.SEEK_TO_PREVIOUS_SYNC)
    }

    /**
     * The next frame, or null after the last. [convert] reads the Image before its buffer goes back to
     * the decoder; frames whose time is not [wanted] are dropped unread. [guard] throws to stop.
     */
    fun <T : Any> next(
        guard: () -> Unit,
        wanted: (Long) -> Boolean = { true },
        convert: (Image, ColorMatrix) -> T,
    ): DecodedFrame<T>? {
        if (ended) return null
        var progress = now()
        while (true) {
            guard()
            if (now() - progress > STALL_MS) throw SpikeError("decode_stalled")
            val decodeStarted = now()
            try {
                while (!inputDone) {
                    val input = codec.dequeueInputBuffer(if (eagerInput) 0 else 10_000)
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
                    if (!eagerInput || input < 0) break
                }
                val output = codec.dequeueOutputBuffer(info, 10_000)
                if (output < 0) {
                    if (output == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED) {
                        val format = codec.outputFormat
                        if (!squarePixels(format)) throw SpikeError("unsupported_pixel_aspect", "decoder output")
                        matrix = ColorMatrix.of(format)
                    }
                    decodeMs += now() - decodeStarted
                    continue
                }
                progress = now()
                ended = info.flags and MediaCodec.BUFFER_FLAG_END_OF_STREAM != 0
                var picture: T? = null
                var converting = 0.0
                try {
                    probe.at("output.dequeued")
                    if (info.size > 0 && wanted(info.presentationTimeUs)) {
                        probe.at("image.get")
                        val image = codec.getOutputImage(output) ?: throw SpikeError("decode_failed", "no image")
                        try {
                            probe.at("image.acquired")
                            decodeMs += now() - decodeStarted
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
                    preprocessMs += now() - converting
                    return DecodedFrame(it, info.presentationTimeUs)
                }
                if (ended) return null
            } catch (error: MediaCodec.CodecException) {
                throw SpikeError("decode_failed", error.diagnosticInfo, decoderTaken(error))
            } catch (error: IllegalStateException) {
                // A decoder that hits an error it cannot report releases itself (seen with 10-bit HEVC).
                throw SpikeError("decode_failed", "decoder stopped")
            }
        }
    }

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

    companion object {
        /**
         * Checks [video] and starts its decoder. [eagerInput] gives the decoder every sample it has
         * room for without waiting; [decoderName] asks for one decoder of the device instead of the
         * platform's choice. [guard] throws to stop.
         */
        fun open(
            video: File,
            probe: Probe = Probe {},
            eagerInput: Boolean = false,
            decoderName: String? = null,
            guard: () -> Unit = {},
        ): ClipReader {
            if (isDenied(video)) throw SpikeError("file_missing", proven = ReadCause.PERMISSION)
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
                probe.at("file.check")
                val unknownCodec = { SpikeError("decode_unsupported", "a video track the device cannot read") }
                if (extractor.trackCount == 0) {
                    val hidden = isMp4OrMov(video) && declaresVideo(video, guard)
                    throw if (hidden) unknownCodec() else unreadable(video, "no readable track")
                }
                if (!isMp4OrMov(video)) throw SpikeError("unsupported_container")
                val track = firstVideoTrack(extractor)
                    ?: throw if (declaresVideo(video, guard)) unknownCodec() else SpikeError("no_video_track")
                if (isCutOff(video, guard)) throw SpikeError("decode_failed", "the file is cut off", ReadCause.CUT_OFF)
                val source = metadata(video)
                val format = extractor.getTrackFormat(track)
                val mime = format.getString(MediaFormat.KEY_MIME)!!
                val stream = streamInfo(format, mime)
                if (!squarePixels(format) || stream.aspect != 1f) {
                    throw SpikeError("unsupported_pixel_aspect", "track")
                }
                // The converters read 8-bit SDR pictures only: refused before a decoder or model is made.
                if (stream.bitDepth > 8) {
                    throw SpikeError(
                        "decode_unsupported", "$mime ${stream.bitDepth}-bit",
                        ReadCause.TEN_BIT.takeIf { stream.bitDepth == 10 },
                    )
                }
                val declaredTransfer = if (format.containsKey(MediaFormat.KEY_COLOR_TRANSFER)) {
                    format.getInteger(MediaFormat.KEY_COLOR_TRANSFER)
                } else {
                    stream.colorTransfer
                }
                if (isHdr(stream.colorTransfer) || isHdr(declaredTransfer)) {
                    throw SpikeError("unsupported_pixel_format", "HDR transfer", ReadCause.HDR_TRANSFER)
                }
                // Media3 names the standard by the primaries, with MediaFormat's own numbers.
                val declaredStandard = if (format.containsKey(MediaFormat.KEY_COLOR_STANDARD)) {
                    format.getInteger(MediaFormat.KEY_COLOR_STANDARD)
                } else {
                    stream.colorStandard
                }
                if (MediaFormat.COLOR_STANDARD_BT2020 in listOf(stream.colorStandard, declaredStandard)) {
                    throw SpikeError("unsupported_pixel_format", "BT.2020 colours", ReadCause.WIDE_COLOUR)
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
                // The box and the stream can differ, and the decoder follows the stream.
                if (format.containsKey(MediaFormat.KEY_WIDTH) && format.containsKey(MediaFormat.KEY_HEIGHT)) {
                    checkPictureSize(format.getInteger(MediaFormat.KEY_WIDTH), format.getInteger(MediaFormat.KEY_HEIGHT))
                }
                checkPictureSize(stream.width, stream.height)
                format.setInteger(
                    MediaFormat.KEY_COLOR_FORMAT,
                    MediaCodecInfo.CodecCapabilities.COLOR_FormatYUV420Flexible,
                )
                val decoder = try {
                    probe.at("codec.create")
                    decoderName?.let(MediaCodec::createByCodecName) ?: MediaCodec.createDecoderByType(mime)
                } catch (error: Exception) {
                    throw SpikeError("decode_unsupported", "$mime ${error.javaClass.simpleName}", decoderTaken(error))
                }
                codec = decoder // released below even when configure or start fails
                probe.at("codec.created")
                try {
                    probe.at("codec.configure")
                    decoder.configure(format, null, null, 0) // no surface: frames are never rotated for us
                    probe.at("codec.start")
                    decoder.start()
                } catch (error: Exception) {
                    throw SpikeError("decode_unsupported", "$mime ${error.javaClass.simpleName}", decoderTaken(error))
                }
                return ClipReader(
                    extractor, decoder, mime, source.rotation, declaredUs, source.frames, eagerInput, probe,
                )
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
    }
}
