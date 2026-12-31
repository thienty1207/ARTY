package app.arty.posespike

import android.graphics.Bitmap
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import app.arty.pose.ColorMatrix
import app.arty.pose.FrameConverter
import app.arty.pose.KotlinConverter
import app.arty.pose.Libyuv
import app.arty.pose.LibyuvConverter
import app.arty.pose.SpikeError
import app.arty.pose.YuvPlanes
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File
import java.nio.ByteBuffer
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.roundToInt
import kotlin.random.Random

/**
 * Both converters against a floating-point BT.601/709 reference with nearest chroma, and against
 * each other. The limits were fixed before the first run: per channel, mean error at most 1.0 and
 * largest error at most 3 against the reference; at most 4 between the converters. Their basis: the
 * Kotlin code uses 8-bit fixed point and truncates (under 1 level plus coefficient rounding), libyuv
 * uses 6-bit coefficients with rounding (under 0.5 level of coefficient error at full chroma).
 */
@RunWith(AndroidJUnit4::class)
class PixelConversionTest {
    private val context = InstrumentationRegistry.getInstrumentation().context
    private val target = InstrumentationRegistry.getInstrumentation().targetContext
    private val results = File(target.getExternalFilesDir(null), "results").apply { mkdirs() }
    private val registry = JSONObject(context.assets.open("model_registry.json").reader().readText())

    private class Errors {
        var pixels = 0L
        val total = DoubleArray(3)
        val largest = DoubleArray(3)
        var over2 = 0L

        fun add(channelErrors: DoubleArray) {
            pixels++
            var big = false
            for (i in 0..2) {
                total[i] += channelErrors[i]
                largest[i] = max(largest[i], channelErrors[i])
                big = big || channelErrors[i] > 2.0
            }
            if (big) over2++
        }

        fun meanError(i: Int) = if (pixels == 0L) 0.0 else total[i] / pixels

        fun toJson(): JSONObject = JSONObject()
            .put("pixels", pixels)
            .put("mean_error_rgb", JSONArray((0..2).map { Math.round(meanError(it) * 1e4) / 1e4 }))
            .put("largest_error_rgb", JSONArray(largest.map { Math.round(it * 1e3) / 1e3 }))
            .put("percent_over_2", if (pixels == 0L) 0.0 else Math.round(over2 * 1e6 / pixels) / 1e4)

        /** Channels over a limit, as messages; empty when within both. */
        fun problems(label: String, mean: Double, largestAllowed: Double): List<String> = (0..2).mapNotNull { i ->
            if (meanError(i) <= mean && largest[i] <= largestAllowed) {
                null
            } else {
                "$label: channel $i mean ${meanError(i)} largest ${largest[i]}"
            }
        }
    }

    /** Y, then R from V, G from U and V, B from U; offsets 16/128 for limited range. */
    private class Reference(matrix: ColorMatrix) {
        private val full = matrix == ColorMatrix.BT601_FULL || matrix == ColorMatrix.BT709_FULL
        private val bt709 = matrix == ColorMatrix.BT709_LIMITED || matrix == ColorMatrix.BT709_FULL
        private val k = when (matrix) {
            ColorMatrix.BT601_LIMITED -> doubleArrayOf(1.596027, 0.391762, 0.812968, 2.017232)
            ColorMatrix.BT601_FULL -> doubleArrayOf(1.402, 0.344136, 0.714136, 1.772)
            ColorMatrix.BT709_LIMITED -> doubleArrayOf(1.792741, 0.213249, 0.532909, 2.112402)
            ColorMatrix.BT709_FULL -> doubleArrayOf(1.5748, 0.187324, 0.468124, 1.8556)
        }

        fun rgb(y: Int, u: Int, v: Int, out: DoubleArray) {
            val luma = if (full) y.toDouble() else 1.164383 * (y - 16)
            val d = u - 128.0
            val e = v - 128.0
            out[0] = (luma + k[0] * e).coerceIn(0.0, 255.0)
            out[1] = (luma - k[1] * d - k[2] * e).coerceIn(0.0, 255.0)
            out[2] = (luma + k[3] * d).coerceIn(0.0, 255.0)
        }

        /** The YUV a colour encodes to, for the colour bars. */
        fun yuv(r: Int, g: Int, b: Int): IntArray {
            val kr = if (bt709) 0.2126 else 0.299
            val kb = if (bt709) 0.0722 else 0.114
            val luma = kr * r + (1 - kr - kb) * g + kb * b
            val cb = (b - luma) / (2 * (1 - kb))
            val cr = (r - luma) / (2 * (1 - kr))
            val y = if (full) luma else 16 + luma * 219 / 255
            val scale = if (full) 1.0 else 224.0 / 255
            return intArrayOf(
                y.roundToInt().coerceIn(0, 255),
                (128 + cb * scale).roundToInt().coerceIn(0, 255),
                (128 + cr * scale).roundToInt().coerceIn(0, 255),
            )
        }
    }

    /** A synthetic decoder frame: the whole coded picture and the planes' strides and layout. */
    private class Frame(
        val codedWidth: Int,
        val codedHeight: Int,
        val layout: String,
        val padding: Int,
        val y: Array<IntArray>,
        val u: Array<IntArray>,
        val v: Array<IntArray>,
    ) {
        fun planes(cropLeft: Int, cropTop: Int, width: Int, height: Int): YuvPlanes {
            val chromaWidth = (codedWidth + 1) / 2
            val chromaHeight = (codedHeight + 1) / 2
            val yStride = codedWidth + padding
            val luma = ByteBuffer.allocateDirect(yStride * codedHeight)
            for (r in 0 until codedHeight) for (c in 0 until codedWidth) luma.put(r * yStride + c, y[r][c].toByte())
            val step = if (layout == "I420") 1 else 2
            val stride = chromaWidth * step + padding
            val uView: ByteBuffer
            val vView: ByteBuffer
            if (layout == "NV12" || layout == "NV21") {
                // As Android gives semi-planar frames: two views of one buffer, one byte apart.
                val both = ByteBuffer.allocateDirect(stride * chromaHeight)
                val uAt = if (layout == "NV12") 0 else 1
                for (r in 0 until chromaHeight) for (c in 0 until chromaWidth) {
                    both.put(r * stride + 2 * c + uAt, u[r][c].toByte())
                    both.put(r * stride + 2 * c + (1 - uAt), v[r][c].toByte())
                }
                val end = stride * (chromaHeight - 1) + 2 * chromaWidth
                uView = both.duplicate().apply { position(uAt).limit(end - 1 + uAt) }.slice()
                vView = both.duplicate().apply { position(1 - uAt).limit(end - uAt) }.slice()
            } else { // "I420" or "spread": separate planes, pixel stride 1 or 2
                uView = ByteBuffer.allocateDirect(stride * chromaHeight)
                vView = ByteBuffer.allocateDirect(stride * chromaHeight)
                for (r in 0 until chromaHeight) for (c in 0 until chromaWidth) {
                    uView.put(r * stride + step * c, u[r][c].toByte())
                    vView.put(r * stride + step * c, v[r][c].toByte())
                }
            }
            return YuvPlanes(luma, yStride, uView, vView, stride, step, cropLeft, cropTop, width, height)
        }
    }

    private fun frame(content: String, codedWidth: Int, codedHeight: Int, layout: String, padding: Int,
                      reference: Reference, random: Random): Frame {
        val chromaWidth = (codedWidth + 1) / 2
        val chromaHeight = (codedHeight + 1) / 2
        if (content == "noise") {
            return Frame(
                codedWidth, codedHeight, layout, padding,
                Array(codedHeight) { IntArray(codedWidth) { random.nextInt(256) } },
                Array(chromaHeight) { IntArray(chromaWidth) { random.nextInt(256) } },
                Array(chromaHeight) { IntArray(chromaWidth) { random.nextInt(256) } },
            )
        }
        val bars = listOf(
            Triple(255, 255, 255), Triple(255, 255, 0), Triple(0, 255, 255), Triple(0, 255, 0),
            Triple(255, 0, 255), Triple(255, 0, 0), Triple(0, 0, 255), Triple(0, 0, 0), Triple(128, 128, 128),
        ).map { reference.yuv(it.first, it.second, it.third) }
        // Vertical bars two chroma samples wide, shifted down the picture, so rotation shows.
        fun bar(chromaColumn: Int, chromaRow: Int) = bars[(chromaColumn / 2 + chromaRow / 3) % bars.size]
        return Frame(
            codedWidth, codedHeight, layout, padding,
            Array(codedHeight) { r -> IntArray(codedWidth) { c -> bar(c / 2, r / 2)[0] } },
            Array(chromaHeight) { r -> IntArray(chromaWidth) { c -> bar(c, r)[1] } },
            Array(chromaHeight) { r -> IntArray(chromaWidth) { c -> bar(c, r)[2] } },
        )
    }

    private fun pixels(bitmap: Bitmap) = IntArray(bitmap.width * bitmap.height).also {
        bitmap.getPixels(it, 0, bitmap.width, 0, 0, bitmap.width, bitmap.height)
    }

    /** The output index of source pixel (row, column) after a clockwise rotation. */
    private fun turnedIndex(row: Int, column: Int, width: Int, height: Int, rotation: Int): Int {
        val outWidth = if (rotation == 90 || rotation == 270) height else width
        return when (rotation) {
            90 -> column * outWidth + (height - 1 - row)
            180 -> (height - 1 - row) * outWidth + (width - 1 - column)
            270 -> (width - 1 - column) * outWidth + row
            else -> row * outWidth + column
        }
    }

    private fun sample(planes: YuvPlanes, row: Int, column: Int, out: IntArray) {
        val sourceRow = row + planes.cropTop
        val sourceColumn = column + planes.cropLeft
        out[0] = planes.y.get(sourceRow * planes.yRowStride + sourceColumn).toInt() and 0xff
        val chroma = (sourceRow / 2) * planes.uvRowStride + (sourceColumn / 2) * planes.uvPixelStride
        out[1] = planes.u.get(chroma).toInt() and 0xff
        out[2] = planes.v.get(chroma).toInt() and 0xff
    }

    /** Errors of `output` against the reference, over every `every`-th pixel of the source. */
    private fun compare(planes: YuvPlanes, output: IntArray, rotation: Int, reference: Reference,
                        errors: Errors, every: Int = 1) {
        val yuv = IntArray(3)
        val expected = DoubleArray(3)
        val difference = DoubleArray(3)
        val total = planes.width * planes.height
        var index = 0
        while (index < total) {
            val row = index / planes.width
            val column = index % planes.width
            sample(planes, row, column, yuv)
            reference.rgb(yuv[0], yuv[1], yuv[2], expected)
            val pixel = output[turnedIndex(row, column, planes.width, planes.height, rotation)]
            assertEquals("alpha", 0xff, pixel ushr 24)
            difference[0] = abs(((pixel shr 16) and 0xff) - expected[0])
            difference[1] = abs(((pixel shr 8) and 0xff) - expected[1])
            difference[2] = abs((pixel and 0xff) - expected[2])
            errors.add(difference)
            index += every
        }
    }

    private fun between(first: IntArray, second: IntArray, errors: Errors) {
        assertEquals(first.size, second.size)
        val difference = DoubleArray(3)
        for (i in first.indices) {
            for (c in 0..2) {
                val shift = 16 - 8 * c
                difference[c] = abs(((first[i] shr shift) and 0xff) - ((second[i] shr shift) and 0xff)).toDouble()
            }
            errors.add(difference)
        }
    }

    @Test
    fun syntheticPlanesMatchTheReference() {
        assertTrue("the libyuv bridge is in this build", Libyuv.available)
        val kotlinErrors = Errors()
        val libyuvErrors = Errors()
        val betweenErrors = Errors()
        val random = Random(20261224)
        val problems = ArrayList<String>()
        var cases = 0
        var fallbackCases = 0
        val layoutsSeen = sortedSetOf<String>()
        for ((width, height) in listOf(64 to 48, 65 to 47, 48 to 64, 2 to 2)) {
            for (layout in listOf("I420", "NV12", "NV21", "spread")) {
                for ((cropLeft, cropTop, padding) in listOf(Triple(0, 0, 0), Triple(8, 6, 16), Triple(7, 5, 3))) {
                    for (matrix in ColorMatrix.entries) {
                        for (content in listOf("bars", "noise")) {
                            val reference = Reference(matrix)
                            val source = frame(
                                content, width + cropLeft + padding / 2, height + cropTop + padding / 2,
                                layout, padding, reference, random,
                            )
                            val planes = source.planes(cropLeft, cropTop, width, height)
                            for (rotation in listOf(0, 90, 180, 270)) {
                                val label = "${width}x$height $layout crop $cropLeft,$cropTop $matrix $content r$rotation"
                                val kotlin = KotlinConverter(width, height, rotation)
                                val native = LibyuvConverter(width, height, rotation)
                                val expected = pixels(kotlin.upright(planes, matrix))
                                val actual = pixels(native.upright(planes, matrix))
                                // Chroma cannot be addressed from an odd offset, nor rotated in
                                // step with an odd size or in the general layout: those frames are
                                // Kotlin's, and counted.
                                val handedOver = (cropLeft or cropTop) and 1 == 1 ||
                                    (rotation != 0 && ((width or height) and 1 == 1 || layout == "spread"))
                                assertEquals(label, if (handedOver) 1 else 0, native.fallbackFrames)
                                if (handedOver) fallbackCases++ else layoutsSeen.addAll(native.layouts)
                                val one = Errors()
                                val two = Errors()
                                compare(planes, expected, rotation, reference, one)
                                compare(planes, actual, rotation, reference, two)
                                // Largest errors per case; mean errors over all cases together.
                                problems += one.problems("kotlin $label", Double.MAX_VALUE, 3.0)
                                problems += two.problems("libyuv $label", Double.MAX_VALUE, 3.0)
                                compare(planes, expected, rotation, reference, kotlinErrors)
                                if (!handedOver) compare(planes, actual, rotation, reference, libyuvErrors)
                                val gap = Errors()
                                between(expected, actual, gap)
                                problems += gap.problems("kotlin vs libyuv $label", Double.MAX_VALUE, 4.0)
                                if (!handedOver) between(expected, actual, betweenErrors)
                                cases++
                            }
                        }
                    }
                }
            }
        }
        problems += kotlinErrors.problems("kotlin, all cases", 1.0, 3.0)
        problems += libyuvErrors.problems("libyuv, all cases", 1.0, 3.0)
        problems += betweenErrors.problems("kotlin vs libyuv, all cases", 4.0, 4.0)
        File(results, "pixels_synthetic.json").writeText(
            JSONObject()
                .put("cases", cases)
                .put("odd_cases_converted_by_kotlin", fallbackCases)
                .put("problems", JSONArray(problems.take(50)))
                .put("problem_count", problems.size)
                .put("libyuv_layouts", JSONArray(layoutsSeen.toList()))
                .put("libyuv_version", Libyuv.version())
                .put("libyuv_cpu", Libyuv.cpu())
                .put("limits", "against reference: mean<=1.0 over all cases, largest<=3; between converters: largest<=4")
                .put("kotlin_vs_reference", kotlinErrors.toJson())
                .put("libyuv_vs_reference", libyuvErrors.toJson())
                .put("kotlin_vs_libyuv", betweenErrors.toJson())
                .toString(2),
        )
        assertTrue(problems.take(10).joinToString("\n"), problems.isEmpty())
    }

    /** A bad buffer, bitmap or argument is a stable error, and the next frame converts as before. */
    @Test
    fun theBridgeRefusesBadInputAndKeepsWorking() {
        assertTrue(Libyuv.available)
        val matrix = ColorMatrix.BT601_LIMITED
        val good = frame("bars", 64, 48, "I420", 0, Reference(matrix), Random(1)).planes(0, 0, 64, 48)
        val converter = LibyuvConverter(64, 48, 0)
        val expected = pixels(converter.upright(good, matrix))
        val output = Bitmap.createBitmap(64, 48, Bitmap.Config.ARGB_8888)
        fun direct(y: ByteBuffer = good.y, crop: Int = 0, number: Int = 0, bitmap: Bitmap = output) =
            Libyuv.android420ToBitmap(
                y, good.yRowStride, good.u, good.v, good.uvRowStride, good.uvPixelStride,
                crop, crop, 64, 48, number, bitmap,
            )
        fun rotate(rotation: Int, i420: ByteBuffer) = Libyuv.android420ToI420Rotated(
            good.y, good.yRowStride, good.u, good.v, good.uvRowStride, good.uvPixelStride,
            0, 0, 64, 48, rotation, i420,
        )
        assertEquals("not a direct buffer", -1, direct(y = ByteBuffer.allocate(64 * 48)))
        assertEquals("short plane", -2, direct(y = ByteBuffer.allocateDirect(10)))
        assertEquals("odd crop", -3, direct(crop = 1))
        assertEquals("unknown matrix", -3, direct(number = 9))
        assertEquals("wrong bitmap", -4, direct(bitmap = Bitmap.createBitmap(32, 48, Bitmap.Config.ARGB_8888)))
        assertEquals("short rotation buffer", -1, rotate(90, ByteBuffer.allocateDirect(100)))
        assertEquals("unknown rotation", -3, rotate(45, ByteBuffer.allocateDirect(64 * 48 * 2)))
        assertEquals("short I420", -1, Libyuv.i420ToBitmap(ByteBuffer.allocateDirect(10), 64, 48, 0, output))

        val broken = YuvPlanes(
            ByteBuffer.allocateDirect(10), good.yRowStride, good.u, good.v, good.uvRowStride,
            good.uvPixelStride, 0, 0, 64, 48,
        )
        val code = try {
            converter.upright(broken, matrix)
            "accepted"
        } catch (error: SpikeError) {
            error.code
        }
        assertEquals("convert_failed", code)
        assertArrayEquals(expected, pixels(converter.upright(good, matrix)))
    }

    /** Real decoded frames of the packed licensed clips; dumps a few for comparison on the host. */
    @Test
    fun decodedFramesAgree() {
        val names = context.assets.list("").orEmpty()
            .filter { it in setOf("real_punt.mp4", "real_punt_rotated.mp4", "real_punt_vfr.mp4") }
        assumeTrue("no real clips packed", names.isNotEmpty())
        assertTrue(Libyuv.available)
        val dump = InstrumentationRegistry.getArguments().getString("dumpFrames") == "true"
        // Only this run's frames of this build may be compared on the host (P14-13).
        val frames = File(results, "frames").apply {
            deleteRecursively()
            mkdirs()
        }
        val build = if (dump) sha256(File(context.packageCodePath)) else ""
        val extractor = PoseExtractor(context, registry)
        val problems = ArrayList<String>()
        val report = JSONObject()
        for (name in names) {
            val file = File(target.cacheDir, name)
            context.assets.open(name).use { input -> file.outputStream().use { input.copyTo(it) } }
            val kotlinErrors = Errors()
            val libyuvErrors = Errors()
            val gap = Errors()
            var converters: Pair<FrameConverter, FrameConverter>? = null
            var count = 0
            var matrixName = ""
            extractor.forEachFrame(file) { planes, matrix, rotation ->
                val (kotlin, native) = converters ?: Pair(
                    KotlinConverter(planes.width, planes.height, rotation),
                    LibyuvConverter(planes.width, planes.height, rotation),
                ).also { converters = it }
                matrixName = matrix.name
                val expected = pixels(kotlin.upright(planes, matrix))
                val actual = pixels(native.upright(planes, matrix))
                between(expected, actual, gap)
                val reference = Reference(matrix)
                compare(planes, expected, rotation, reference, kotlinErrors, every = 13)
                compare(planes, actual, rotation, reference, libyuvErrors, every = 13)
                if (dump && (count == 0 || count == 48)) {
                    val stem = "${name.removeSuffix(".mp4")}_$count"
                    File(frames, "$stem.i420").writeBytes(cropped(planes))
                    File(frames, "$stem.kotlin.argb").writeBytes(bytes(expected))
                    File(frames, "$stem.libyuv.argb").writeBytes(bytes(actual))
                    File(frames, "$stem.json").writeText(
                        JSONObject().put("width", planes.width).put("height", planes.height)
                            .put("rotation", rotation).put("frame", count).put("matrix", matrix.name)
                            .put("build", build).toString(),
                    )
                }
                count++
            }
            file.delete()
            val (_, native) = converters!!
            assertEquals(name, 0, native.fallbackFrames)
            report.put(
                name,
                JSONObject()
                    .put("frames", count)
                    .put("matrix", matrixName)
                    .put("libyuv_layouts", JSONArray(native.layouts.toList()))
                    .put("kotlin_vs_libyuv", gap.toJson())
                    .put("kotlin_vs_reference_every_13th", kotlinErrors.toJson())
                    .put("libyuv_vs_reference_every_13th", libyuvErrors.toJson()),
            )
            problems += gap.problems("kotlin vs libyuv $name", 4.0, 4.0)
            problems += kotlinErrors.problems("kotlin $name", 1.0, 3.0)
            problems += libyuvErrors.problems("libyuv $name", 1.0, 3.0)
        }
        File(results, "pixels_decoded.json").writeText(report.toString(2))
        assertTrue(problems.joinToString("\n"), problems.isEmpty())
    }

    private fun cropped(planes: YuvPlanes): ByteArray {
        val chromaWidth = (planes.width + 1) / 2
        val chromaHeight = (planes.height + 1) / 2
        val out = ByteArray(planes.width * planes.height + 2 * chromaWidth * chromaHeight)
        val yuv = IntArray(3)
        var i = 0
        for (r in 0 until planes.height) for (c in 0 until planes.width) {
            sample(planes, r, c, yuv)
            out[i++] = yuv[0].toByte()
        }
        for (channel in 1..2) {
            for (r in 0 until chromaHeight) for (c in 0 until chromaWidth) {
                sample(planes, 2 * r, 2 * c, yuv)
                out[i++] = yuv[channel].toByte()
            }
        }
        return out
    }

    private fun bytes(argb: IntArray): ByteArray {
        val buffer = ByteBuffer.allocate(argb.size * 4)
        buffer.asIntBuffer().put(argb)
        return buffer.array()
    }
}
