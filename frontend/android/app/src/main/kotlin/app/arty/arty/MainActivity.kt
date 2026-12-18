package app.arty.arty

import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine

class MainActivity : FlutterActivity() {
    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        // SPEC-002: typed bridge to the on-device media probe (see pigeons/media_probe.dart).
        MediaProbeHostApi.setUp(flutterEngine.dartExecutor.binaryMessenger, MediaProbeHandler())
    }
}
