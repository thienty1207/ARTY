package app.arty.arty

import android.content.Context
import app.arty.pose.PoseSessionHost
import app.arty.pose.PoseSessionHostApi
import io.flutter.plugin.common.BinaryMessenger

/**
 * Built only with -Party.poseTrial=true (ADR-033, see build.gradle.kts). Puts the native pose
 * session behind its bridge and returns what takes it away again.
 */
fun registerPoseSession(context: Context, messenger: BinaryMessenger): () -> Unit {
    val host = PoseSessionHost(context.applicationContext)
    PoseSessionHostApi.setUp(messenger, host)
    return {
        PoseSessionHostApi.setUp(messenger, null)
        host.detach()
    }
}
