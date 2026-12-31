package app.arty.pose

import android.graphics.Bitmap
import android.graphics.ImageFormat
import android.media.Image
import android.media.MediaFormat
import android.os.SystemClock
import android.util.Log
import java.nio.ByteBuffer

/** One cropped YUV_420_888 frame as views of its planes; nothing is copied. */
class YuvPlanes(
    val y: ByteBuffer,
    val yRowStride: Int,
    val u: ByteBuffer,
    val v: ByteBuffer,
    val uvRowStride: Int,
    val uvPixelStride: Int,
    val cropLeft: Int,
    val cropTop: Int,
    val width: Int,
    val height: Int,
) {
    init {
        checkPictureSize(width, height) // the decoder's own size: every buffer and bitmap is made for it
    }

    companion object {
        fun of(image: Image): YuvPlanes {
            // The converters read 8-bit planes; a 10-bit (P010) buffer would turn into noise.
            if (image.format != ImageFormat.YUV_420_888) {
                throw SpikeError(
                    "unsupported_pixel_format", "format ${image.format}",
                    ReadCause.TEN_BIT.takeIf { image.format == ImageFormat.YCBCR_P010 },
                )
            }
            val (y, u, v) = image.planes
            if (y.pixelStride != 1 || u.rowStride != v.rowStride || u.pixelStride != v.pixelStride) {
                throw SpikeError("unsupported_pixel_format", "plane strides")
            }
            val crop = image.cropRect
            return YuvPlanes(
                y.buffer.slice(), y.rowStride, u.buffer.slice(), v.buffer.slice(), u.rowStride, u.pixelStride,
                crop.left, crop.top, crop.width(), crop.height(),
            )
        }
    }
}

/** PQ and HLG pictures need tone mapping, which this pipeline does not have. */
internal fun isHdr(transfer: Int) =
    transfer == MediaFormat.COLOR_TRANSFER_ST2084 || transfer == MediaFormat.COLOR_TRANSFER_HLG

/** How the decoder's samples become RGB; the order is the matrix number of the JNI bridge. */
enum class ColorMatrix {
    BT601_LIMITED,
    BT601_FULL,
    BT709_LIMITED,
    BT709_FULL;

    companion object {
        /**
         * From the decoder's output format: BT.601 limited when it says nothing (as FFmpeg in the
         * Python reference). BT.2020 is refused rather than converted with the wrong matrix.
         */
        fun of(format: MediaFormat): ColorMatrix {
            fun has(key: String, value: Int) = format.containsKey(key) && format.getInteger(key) == value
            if (has(MediaFormat.KEY_COLOR_STANDARD, MediaFormat.COLOR_STANDARD_BT2020)) {
                throw SpikeError("unsupported_pixel_format", "BT.2020 colours", ReadCause.WIDE_COLOUR)
            }
            if (format.containsKey(MediaFormat.KEY_COLOR_TRANSFER) &&
                isHdr(format.getInteger(MediaFormat.KEY_COLOR_TRANSFER))
            ) {
                throw SpikeError("unsupported_pixel_format", "HDR transfer", ReadCause.HDR_TRANSFER)
            }
            val full = has(MediaFormat.KEY_COLOR_RANGE, MediaFormat.COLOR_RANGE_FULL)
            return if (has(MediaFormat.KEY_COLOR_STANDARD, MediaFormat.COLOR_STANDARD_BT709)) {
                if (full) BT709_FULL else BT709_LIMITED
            } else {
                if (full) BT601_FULL else BT601_LIMITED
            }
        }
    }
}

/** Wall-clock milliseconds of each conversion step over one run's frames. */
class ConversionTimes {
    var copyMs = 0.0
    var rotateMs = 0.0
    var convertMs = 0.0
    var bitmapMs = 0.0
}

private fun clock() = SystemClock.elapsedRealtimeNanos() / 1e6

/**
 * Frames of one size to an upright ARGB_8888 bitmap, rotated clockwise exactly once. The bitmap and
 * the working buffers are reused from frame to frame.
 */
abstract class FrameConverter(val width: Int, val height: Int, val rotation: Int, val times: ConversionTimes) {
    /** The code that really converts: "kotlin" or "libyuv". */
    abstract val implementation: String

    /** Frames that libyuv was asked for and Kotlin converted. */
    open val fallbackFrames: Int get() = 0

    /** Chroma layouts seen, for the record. */
    val layouts = sortedSetOf<String>()

    private val turned = rotation == 90 || rotation == 270
    val outWidth = if (turned) height else width
    val outHeight = if (turned) width else height
    protected val bitmap: Bitmap = Bitmap.createBitmap(outWidth, outHeight, Bitmap.Config.ARGB_8888)

    abstract fun upright(frame: YuvPlanes, matrix: ColorMatrix): Bitmap

    /** Frees the reused bitmap; the converter is not used after this. */
    open fun close() = bitmap.recycle()

    companion object {
        /** "kotlin" or "libyuv"; Kotlin, visibly, when the native library cannot be loaded. */
        fun create(
            requested: String,
            width: Int,
            height: Int,
            rotation: Int,
            times: ConversionTimes = ConversionTimes(),
        ): FrameConverter = when (requested) {
            "kotlin" -> KotlinConverter(width, height, rotation, times)
            "libyuv" -> if (Libyuv.available) {
                LibyuvConverter(width, height, rotation, times)
            } else {
                KotlinConverter(width, height, rotation, times)
            }
            else -> throw SpikeError("converter_unknown", requested)
        }
    }
}

/** The reference: per-pixel Kotlin in 8-bit fixed point, nearest chroma sample. */
class KotlinConverter(
    width: Int,
    height: Int,
    rotation: Int,
    times: ConversionTimes = ConversionTimes(),
) : FrameConverter(width, height, rotation, times) {
    override val implementation = "kotlin"
    private val pixels = IntArray(width * height)
    private val planes = Array(3) { ByteArray(0) }

    override fun upright(frame: YuvPlanes, matrix: ColorMatrix): Bitmap {
        var started = clock()
        val views = arrayOf(frame.y, frame.u, frame.v)
        for (i in 0..2) {
            val view = views[i].duplicate() // the frame's buffers keep their position
            if (planes[i].size != view.remaining()) planes[i] = ByteArray(view.remaining())
            view.get(planes[i])
        }
        times.copyMs += clock() - started
        layouts.add(if (frame.uvPixelStride == 1) "planar" else "interleaved")

        started = clock()
        val (yData, uData, vData) = Triple(planes[0], planes[1], planes[2])
        val yRow = frame.yRowStride
        val cRow = frame.uvRowStride
        val cStep = frame.uvPixelStride
        // Y scale and offset, then V to R, U to G, V to G and U to B; 8 fraction bits.
        val k = when (matrix) {
            ColorMatrix.BT601_LIMITED -> intArrayOf(298, 16, 409, 100, 208, 516)
            ColorMatrix.BT601_FULL -> intArrayOf(256, 0, 359, 88, 183, 454)
            ColorMatrix.BT709_LIMITED -> intArrayOf(298, 16, 459, 55, 136, 541)
            ColorMatrix.BT709_FULL -> intArrayOf(256, 0, 403, 48, 120, 475)
        }
        val yScale = k[0]
        val yOffset = k[1]
        val rv = k[2]
        val gu = k[3]
        val gv = k[4]
        val bu = k[5]
        // Locals only inside the loop: a debuggable build does not inline property getters, and a
        // call per pixel would make this reference slower than it is (it did, by about 30%).
        val width = width
        val height = height
        val outWidth = outWidth
        val rotation = rotation
        val cropLeft = frame.cropLeft
        val cropTop = frame.cropTop
        val argb = pixels
        for (row in 0 until height) {
            val lumaLine = (row + cropTop) * yRow + cropLeft
            val chromaLine = ((row + cropTop) shr 1) * cRow
            for (column in 0 until width) {
                val c = ((yData[lumaLine + column].toInt() and 0xff) - yOffset) * yScale + 128
                val chroma = chromaLine + ((column + cropLeft) shr 1) * cStep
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
                argb[target] = -0x1000000 or (r shl 16) or (g shl 8) or b
            }
        }
        times.convertMs += clock() - started

        started = clock()
        bitmap.setPixels(pixels, 0, outWidth, 0, 0, outWidth, outHeight)
        times.bitmapMs += clock() - started
        return bitmap
    }
}

/** The JNI bridge (src/main/cpp/arty_yuv.cpp) to libyuv, pinned by scripts/prepare_libyuv.py. */
object Libyuv {
    /** False when the native library is missing from the build or cannot be loaded. */
    val available: Boolean = try {
        System.loadLibrary("arty_yuv")
        true
    } catch (error: UnsatisfiedLinkError) {
        Log.w("arty_pose", "libyuv bridge not loaded: ${error.javaClass.simpleName}")
        false
    }

    /** The result of a rotation libyuv cannot do for this chroma layout. */
    const val CANNOT_ROTATE = -6

    external fun version(): Int

    external fun cpu(): String

    external fun android420ToBitmap(
        y: ByteBuffer, yRowStride: Int, u: ByteBuffer, v: ByteBuffer, uvRowStride: Int, uvPixelStride: Int,
        cropLeft: Int, cropTop: Int, width: Int, height: Int, matrix: Int, bitmap: Bitmap,
    ): Int

    external fun android420ToI420Rotated(
        y: ByteBuffer, yRowStride: Int, u: ByteBuffer, v: ByteBuffer, uvRowStride: Int, uvPixelStride: Int,
        cropLeft: Int, cropTop: Int, width: Int, height: Int, rotation: Int, i420: ByteBuffer,
    ): Int

    external fun i420ToBitmap(i420: ByteBuffer, width: Int, height: Int, matrix: Int, bitmap: Bitmap): Int
}

/**
 * libyuv from the decoder's buffers into the bitmap; rotation goes through one reused I420 buffer.
 * Kotlin converts, and [fallbackFrames] counts, the frames libyuv cannot do exactly: an odd crop
 * offset, an odd size to be rotated (chroma would shift by a sample) or a chroma layout libyuv
 * cannot rotate. Decoded 4:2:0 video has even sizes and offsets and planar or semi-planar chroma.
 */
class LibyuvConverter(
    width: Int,
    height: Int,
    rotation: Int,
    times: ConversionTimes = ConversionTimes(),
) : FrameConverter(width, height, rotation, times) {
    override val implementation = "libyuv"
    private var fallbacks = 0
    override val fallbackFrames: Int get() = fallbacks
    private var fallback: KotlinConverter? = null
    private val rotated: ByteBuffer? = if (rotation == 0) {
        null
    } else {
        ByteBuffer.allocateDirect(outWidth * outHeight + 2 * ((outWidth + 1) / 2) * ((outHeight + 1) / 2))
    }

    private fun inKotlin(frame: YuvPlanes, matrix: ColorMatrix): Bitmap {
        val kotlin = fallback ?: KotlinConverter(width, height, rotation, times).also { fallback = it }
        fallbacks++
        return kotlin.upright(frame, matrix)
    }

    override fun upright(frame: YuvPlanes, matrix: ColorMatrix): Bitmap {
        val odd = (frame.cropLeft or frame.cropTop) and 1 != 0 || (rotation != 0 && (width or height) and 1 != 0)
        if (odd) return inKotlin(frame, matrix)
        val scratch = rotated
        var started = clock()
        val layout = if (scratch == null) {
            val result = checked(
                Libyuv.android420ToBitmap(
                    frame.y, frame.yRowStride, frame.u, frame.v, frame.uvRowStride, frame.uvPixelStride,
                    frame.cropLeft, frame.cropTop, width, height, matrix.ordinal, bitmap,
                ),
            )
            times.convertMs += clock() - started
            result
        } else {
            val result = Libyuv.android420ToI420Rotated(
                frame.y, frame.yRowStride, frame.u, frame.v, frame.uvRowStride, frame.uvPixelStride,
                frame.cropLeft, frame.cropTop, width, height, rotation, scratch,
            )
            if (result == Libyuv.CANNOT_ROTATE) return inKotlin(frame, matrix)
            checked(result)
            times.rotateMs += clock() - started
            started = clock()
            checked(Libyuv.i420ToBitmap(scratch, outWidth, outHeight, matrix.ordinal, bitmap))
            times.convertMs += clock() - started
            result
        }
        layouts.add(LAYOUTS[layout])
        return bitmap
    }

    override fun close() {
        fallback?.close()
        super.close()
    }

    private fun checked(result: Int): Int {
        if (result < 0) throw SpikeError("convert_failed", "libyuv bridge $result")
        return result
    }

    private companion object {
        val LAYOUTS = listOf("I420", "NV21", "NV12", "other")
    }
}

/** Decoded frames as upright bitmaps of one size, always in the same buffers. */
class UprightPictures(
    private val converterName: String,
    private val rotation: Int,
    private val times: ConversionTimes = ConversionTimes(),
) : AutoCloseable {
    var converter: FrameConverter? = null
        private set

    /** The code that converted the last picture: "libyuv" or "kotlin". */
    var lastImplementation = ""
        private set

    /** The bitmap is overwritten by the next call. */
    fun of(image: Image, matrix: ColorMatrix): Bitmap {
        val planes = YuvPlanes.of(image)
        val used = converter
            ?: FrameConverter.create(converterName, planes.width, planes.height, rotation, times).also { converter = it }
        // One picture size per clip: landmarks are normalised to it.
        if (planes.width != used.width || planes.height != used.height) {
            throw SpikeError("unsupported_size_change")
        }
        val before = used.fallbackFrames
        return used.upright(planes, matrix).also {
            lastImplementation = if (used.fallbackFrames > before) "kotlin" else used.implementation
        }
    }

    override fun close() {
        converter?.close()
    }
}
