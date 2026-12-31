package app.arty.arty

import android.content.Context
import io.flutter.plugin.common.BinaryMessenger

/**
 * Built without -Party.poseTrial=true (ADR-033, see build.gradle.kts): the app has no native pose
 * session, and there is nothing to take away.
 */
@Suppress("UNUSED_PARAMETER")
fun registerPoseSession(context: Context, messenger: BinaryMessenger): () -> Unit = {}
