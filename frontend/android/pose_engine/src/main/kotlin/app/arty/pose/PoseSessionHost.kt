package app.arty.pose

import android.content.Context
import android.os.Handler
import android.os.Looper
import android.util.Log
import java.io.File
import java.util.concurrent.Executors

/**
 * Answers Dart (pigeons/pose_session.dart). Dart calls on the platform thread and is answered there;
 * all work is done one call at a time on a single worker thread. [converterName] is "libyuv" or
 * "kotlin".
 */
class PoseSessionHost(
    context: Context,
    private val converterName: String = "libyuv",
    private val probe: Probe = Probe {},
) : PoseSessionHostApi {
    private class Call(val sessionId: String, val opens: Boolean) {
        @Volatile
        var cancelled = false

        fun check() {
            if (cancelled) throw SpikeError("cancelled")
        }
    }

    private val context = context.applicationContext ?: context // an instrumentation has none
    private val platform = Handler(Looper.getMainLooper())
    private val worker = Executors.newSingleThreadExecutor { Thread(it, "arty-pose") }

    // Platform thread only.
    private val calls = mutableSetOf<Call>()
    private var detached = false

    // Worker thread only.
    private val sessions = HashMap<String, PoseSession>()

    override fun open(sessionId: String, path: String, callback: (Result<OpenedClip>) -> Unit) =
        answer(Call(sessionId, opens = true), callback) { guard ->
            if (sessionId in sessions) throw SpikeError("already_open")
            val session = PoseSession(File(path), PoseModels.packed(context, probe), converterName, probe)
            session.open(guard).also { sessions[sessionId] = session }
        }

    override fun showFrame(
        sessionId: String,
        index: Long,
        maxSide: Long,
        variant: String,
        callback: (Result<ShownPicture>) -> Unit,
    ) = answer(Call(sessionId, opens = false), callback) { guard ->
        alone(sessionId).showFrame(index, maxSide, variant, guard)
    }

    override fun startFollowing(sessionId: String, variant: String, callback: (Result<FollowingStarted>) -> Unit) =
        answer(Call(sessionId, opens = false), callback) { guard ->
            alone(sessionId).startFollowing(variant, guard)
        }

    override fun next(sessionId: String, callback: (Result<NextFrame?>) -> Unit) =
        answer(Call(sessionId, opens = false), callback) { guard -> session(sessionId).next(guard) }

    override fun look(sessionId: String, regions: List<PixelRegion>, callback: (Result<List<SeenPoses>>) -> Unit) =
        answer(Call(sessionId, opens = false), callback) { guard -> session(sessionId).look(regions, guard) }

    override fun colours(sessionId: String, xy: IntArray, callback: (Result<ByteArray>) -> Unit) =
        answer(Call(sessionId, opens = false), callback) { session(sessionId).colours(xy) }

    override fun cancel(sessionId: String) {
        if (detached) return
        // An opening that already finished on the worker still answers `cancelled`: it must not stay.
        val opening = stopCalls(sessionId)
        worker.execute {
            if (opening) sessions.remove(sessionId)?.close() else sessions[sessionId]?.stopFollowing()
        }
    }

    override fun close(sessionId: String, callback: (Result<Unit>) -> Unit) {
        if (detached) return callback(Result.success(Unit))
        stopCalls(sessionId)
        worker.execute {
            sessions.remove(sessionId)?.close()
            platform.post { if (!detached) callback(Result.success(Unit)) }
        }
    }

    /** The Flutter engine goes away: everything is released and nobody is answered. Platform thread. */
    fun detach() {
        if (detached) return
        detached = true
        calls.forEach { it.cancelled = true }
        worker.execute {
            sessions.values.forEach { it.close() }
            sessions.clear()
        }
        worker.shutdown()
    }

    /** Whether one of the stopped calls was opening the session. */
    private fun stopCalls(sessionId: String): Boolean {
        val stopped = calls.filter { it.sessionId == sessionId }
        stopped.forEach { it.cancelled = true }
        return stopped.any { it.opens }
    }

    private fun session(id: String): PoseSession = sessions[id] ?: throw SpikeError("not_open")

    /** A decoder and a model for one clip at a time. */
    private fun alone(id: String): PoseSession {
        val session = session(id)
        if (sessions.values.any { it !== session && it.isFollowing }) throw SpikeError("busy")
        return session
    }

    private fun <T> answer(call: Call, callback: (Result<T>) -> Unit, work: (guard: () -> Unit) -> T) {
        if (detached) return callback(failure(SpikeError("cancelled")))
        calls += call
        worker.execute {
            val result = try {
                call.check()
                Result.success(work(call::check))
            } catch (error: SpikeError) {
                failure(error)
            } catch (error: Throwable) { // the worker lives on; the name alone says no more than a code
                Log.w("arty_pose", "a call failed: ${error.javaClass.simpleName}")
                failure(SpikeError("internal_error"))
            }
            platform.post {
                calls -= call
                if (!detached) callback(if (call.cancelled) failure(SpikeError("cancelled")) else result)
            }
        }
    }

    private fun <T> failure(error: SpikeError): Result<T> =
        Result.failure(FlutterError(error.code, null, error.proven?.sentAs))
}
