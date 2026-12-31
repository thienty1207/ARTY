package app.arty.posespike

import android.opengl.EGL14
import android.opengl.EGLConfig
import android.opengl.GLES20
import android.os.Process
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import app.arty.pose.Probe
import app.arty.pose.SpikeError
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assume.assumeTrue
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File
import kotlin.math.abs

/**
 * Small experiments next to the spike's pipeline, never part of it: `-e trials default,threads1,...`
 * times each named [Trial] in turn, `-e rounds N` times over, and compares its poses with the
 * default's. A GPU trial can take the process down, so run it alone (`-e trials default,gpu`).
 * Writes trials.json and one pose file per trial.
 */
@RunWith(AndroidJUnit4::class)
class PoseTrialTest {
    private val context = InstrumentationRegistry.getInstrumentation().context
    private val target = InstrumentationRegistry.getInstrumentation().targetContext
    private val arguments = InstrumentationRegistry.getArguments()
    private val converter = arguments.getString("converter") ?: "libyuv"
    private val results = File(target.getExternalFilesDir(null), "results/trials").apply { mkdirs() }
    private val registry = JSONObject(context.assets.open("model_registry.json").reader().readText())

    private val known = mapOf(
        "default" to Trial(),
        "xnnpack_off" to Trial(xnnpack = false),
        "xnnpack" to Trial(xnnpack = true),
        "threads1" to Trial(threads = 1),
        "threads2" to Trial(threads = 2),
        "threads4" to Trial(threads = 4),
        "threads8" to Trial(threads = 8),
        "one_pose" to Trial(numPoses = 1),
        "eager_input" to Trial(eagerInput = true),
        "software_decoder" to Trial(decoderName = "c2.android.avc.decoder"),
        "gpu" to Trial(gpu = true),
    )

    private var linesRead = 0

    /** What MediaPipe and TFLite logged since the last call: the backend that really ran. */
    private fun backendLog(): JSONArray {
        val process = ProcessBuilder("logcat", "-d", "-v", "raw", "--pid=${Process.myPid()}").start()
        val lines = process.inputStream.bufferedReader().readLines()
        val telling = Regex("delegate|XNNPACK|renderer|GL version|OpenCL|fall", RegexOption.IGNORE_CASE)
        val fresh = lines.drop(if (lines.size < linesRead) 0 else linesRead) // fewer: the buffer was cut
        linesRead = lines.size
        return JSONArray(fresh.filter { telling.containsMatchIn(it) }.distinct().take(20))
    }

    /** The OpenGL ES implementation behind a small off-screen surface; a software one names itself. */
    private fun gl(): JSONObject {
        val display = EGL14.eglGetDisplay(EGL14.EGL_DEFAULT_DISPLAY)
        EGL14.eglInitialize(display, IntArray(1), 0, IntArray(1), 0)
        val configs = arrayOfNulls<EGLConfig>(1)
        val wanted = intArrayOf(
            EGL14.EGL_RENDERABLE_TYPE, EGL14.EGL_OPENGL_ES2_BIT, EGL14.EGL_SURFACE_TYPE, EGL14.EGL_PBUFFER_BIT, EGL14.EGL_NONE,
        )
        EGL14.eglChooseConfig(display, wanted, 0, configs, 0, 1, IntArray(1), 0)
        val version = intArrayOf(EGL14.EGL_CONTEXT_CLIENT_VERSION, 2, EGL14.EGL_NONE)
        val gl = EGL14.eglCreateContext(display, configs[0], EGL14.EGL_NO_CONTEXT, version, 0)
        val size = intArrayOf(EGL14.EGL_WIDTH, 1, EGL14.EGL_HEIGHT, 1, EGL14.EGL_NONE)
        val surface = EGL14.eglCreatePbufferSurface(display, configs[0], size, 0)
        EGL14.eglMakeCurrent(display, surface, surface, gl)
        val found = JSONObject()
            .put("vendor", GLES20.glGetString(GLES20.GL_VENDOR) ?: JSONObject.NULL)
            .put("renderer", GLES20.glGetString(GLES20.GL_RENDERER) ?: JSONObject.NULL)
            .put("version", GLES20.glGetString(GLES20.GL_VERSION) ?: JSONObject.NULL)
        EGL14.eglMakeCurrent(display, EGL14.EGL_NO_SURFACE, EGL14.EGL_NO_SURFACE, EGL14.EGL_NO_CONTEXT)
        EGL14.eglDestroySurface(display, surface)
        EGL14.eglDestroyContext(display, gl)
        return found
    }

    /** Frames whose status differs, and the largest x/y distance in pixels where both have a pose. */
    private fun difference(reference: JSONObject, other: JSONObject): JSONObject {
        val one = reference.getJSONArray("frames")
        val two = other.getJSONArray("frames")
        var statuses = abs(one.length() - two.length())
        var compared = 0
        var largest = 0.0
        val size = listOf(reference.getInt("display_width"), reference.getInt("display_height"))
        for (i in 0 until minOf(one.length(), two.length())) {
            val a = one.getJSONObject(i)
            val b = two.getJSONObject(i)
            if (a.getString("status") != b.getString("status")) statuses++
            val from = a.optJSONArray("landmarks") ?: continue
            val to = b.optJSONArray("landmarks") ?: continue
            compared++
            for (point in 0 until from.length()) {
                for (axis in 0..1) {
                    val gap = from.getJSONArray(point).optDouble(axis) - to.getJSONArray(point).optDouble(axis)
                    if (gap.isFinite()) largest = maxOf(largest, abs(gap) * size[axis])
                }
            }
        }
        return JSONObject().put("frames_status_differs", statuses).put("frames_compared", compared)
            .put("largest_px", if (compared == 0) JSONObject.NULL else largest)
    }

    @Test
    fun trials() {
        val names = arguments.getString("trials")?.split(',').orEmpty()
        assumeTrue("not a trial run", names.isNotEmpty())
        val rounds = arguments.getString("rounds")?.toInt() ?: 3
        val clips = (arguments.getString("clips") ?: "real_punt.mp4").split(',')
        val models = (arguments.getString("models") ?: "lite,full").split(',')
        val runs = JSONArray()
        val report = JSONObject().put("converter", converter).put("rounds", rounds)
            .put("build", sha256(File(context.packageCodePath)))
            .put("processors", Runtime.getRuntime().availableProcessors()).put("gl", gl()).put("runs", runs)
        val references = HashMap<String, JSONObject>()
        backendLog()
        for (clip in clips) {
            val file = File(target.cacheDir, clip)
            context.assets.open(clip).use { input -> file.outputStream().use { input.copyTo(it) } }
            for (model in models) {
                for (round in 0 until rounds) {
                    // Another starting trial each round, so that none always runs on a warmer machine.
                    for (name in names.drop(round % names.size) + names.take(round % names.size)) {
                        val stem = "${model}__${clip.substringBeforeLast('.')}"
                        val entry = JSONObject().put("clip", clip).put("model", model).put("round", round).put("trial", name)
                        runs.put(entry)
                        entry.put("memory_before", memoryNow())
                        try {
                            var asked = 0L
                            var mapping = 0L // inside getOutputImage; the rest of decode_ms is waiting and feeding
                            val probe = Probe { event ->
                                if (event == "image.get") asked = System.nanoTime()
                                if (event == "image.acquired") mapping += System.nanoTime() - asked
                            }
                            val extractor = PoseExtractor(context, registry, converter, probe, known.getValue(name))
                            val (sequence, timings) = extractor.extract(file, model, stem)
                            val text = sequence.toString()
                            entry.put("outcome", "ok").put("timings", timings.toJson().put("get_image_ms", mapping / 1e6))
                                .put("poses_sha256", sha256(sequence.getJSONArray("frames").toString().toByteArray()))
                            if (round == 0) File(results, "${name}__$stem.json").writeText(text)
                            if (name == "default") references.getOrPut(stem) { sequence }
                            references[stem]?.let { entry.put("against_default", difference(it, sequence)) }
                        } catch (error: SpikeError) {
                            entry.put("outcome", error.code).put("detail", error.message ?: JSONObject.NULL)
                        }
                        entry.put("memory_after", memoryNow()).put("backend_log", backendLog())
                        File(results, "trials.json").writeText(report.toString()) // survives a native crash
                    }
                }
            }
            file.delete()
        }
        for (i in 0 until runs.length()) {
            val run = runs.getJSONObject(i)
            if (run.getString("trial") == "default") assertEquals("ok", run.getString("outcome"))
        }
    }
}
