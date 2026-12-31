package app.arty.arty

import android.app.Activity
import android.content.Context
import android.os.Build
import app.arty.pose.PoseSessionHost
import app.arty.pose.PoseSessionHostApi
import io.flutter.plugin.common.BinaryMessenger

/**
 * Built only with -Party.poseTrial=true (ADR-033, see build.gradle.kts). Puts the native pose
 * session behind its bridge and returns what takes it away again.
 *
 * From API 33 the system also takes no picture of this build for its list of recent apps: it
 * would show a frame of the user's video. Screenshots taken by hand are not touched.
 */
fun registerPoseSession(context: Context, messenger: BinaryMessenger): () -> Unit {
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
        (context as? Activity)?.setRecentsScreenshotEnabled(false)
    }
    val host = PoseSessionHost(context.applicationContext)
    PoseSessionHostApi.setUp(messenger, host)
    return {
        PoseSessionHostApi.setUp(messenger, null)
        host.detach()
    }
}
