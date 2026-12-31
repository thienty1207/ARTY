package app.arty.pose

import android.content.Context
import com.google.mediapipe.tasks.core.BaseOptions
import com.google.mediapipe.tasks.vision.core.RunningMode
import com.google.mediapipe.tasks.vision.poselandmarker.PoseLandmarker
import org.json.JSONObject
import java.io.IOException
import java.nio.ByteBuffer
import java.security.MessageDigest

/** As the Python reference: two, so that a second person in the picture is noticed. */
const val NUM_POSES = 2

const val POSE_RUNTIME = "mediapipe-tasks-android"

/** The release build.gradle.kts asks for. */
const val POSE_RUNTIME_VERSION = "1.4.0"

/** The registered models, packed as assets. [registry] is `model_registry.json` of the backend. */
class PoseModels(
    private val context: Context,
    private val registry: JSONObject,
    private val probe: Probe = Probe {},
) {
    fun spec(variant: String): JSONObject {
        val models = registry.getJSONArray("models")
        for (i in 0 until models.length()) {
            val model = models.getJSONObject(i)
            if (model.getString("variant") == variant) return model
        }
        throw SpikeError("model_unknown", variant)
    }

    /**
     * Checks size and checksum of the very bytes that are then loaded. The caller closes the result
     * and reports `model.created`.
     */
    fun create(
        spec: JSONObject,
        mode: RunningMode,
        numPoses: Int = NUM_POSES,
        configure: (BaseOptions.Builder) -> Unit = {},
    ): PoseLandmarker {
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
            .setBaseOptions(BaseOptions.builder().setModelAssetBuffer(buffer).also(configure).build())
            .setRunningMode(mode)
            .setNumPoses(numPoses)
            .build()
        return try {
            probe.at("model.create")
            PoseLandmarker.createFromOptions(context, options)
        } catch (error: RuntimeException) {
            throw SpikeError("model_load_failed", error.javaClass.simpleName)
        }
    }

    companion object {
        /** The registry packed with the models. */
        fun packed(context: Context, probe: Probe = Probe {}): PoseModels {
            val text = try {
                context.assets.open("model_registry.json").use { it.readBytes().decodeToString() }
            } catch (error: IOException) {
                throw SpikeError("model_missing", "registry")
            }
            return PoseModels(context, JSONObject(text), probe)
        }
    }
}
