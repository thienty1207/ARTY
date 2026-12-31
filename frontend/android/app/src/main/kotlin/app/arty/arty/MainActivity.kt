package app.arty.arty

import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine

class MainActivity : FlutterActivity() {
    private var mediaProbe: MediaProbeHandler? = null
    private var removePoseSession: (() -> Unit)? = null

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        // SPEC-002: typed bridge to the on-device media probe (see pigeons/media_probe.dart).
        val handler = MediaProbeHandler()
        mediaProbe = handler
        MediaProbeHostApi.setUp(flutterEngine.dartExecutor.binaryMessenger, handler)
        // SPEC-003: nothing is registered unless the build asked for the trial (ADR-033).
        removePoseSession =
            registerPoseSession(this, flutterEngine.dartExecutor.binaryMessenger)
    }

    override fun cleanUpFlutterEngine(flutterEngine: FlutterEngine) {
        // The engine is going away: cancel running probe work and stop the worker thread, so no
        // executor outlives it and nothing keeps reading a video nobody can receive.
        MediaProbeHostApi.setUp(flutterEngine.dartExecutor.binaryMessenger, null)
        mediaProbe?.close()
        mediaProbe = null
        removePoseSession?.invoke()
        removePoseSession = null
        super.cleanUpFlutterEngine(flutterEngine)
    }
}
