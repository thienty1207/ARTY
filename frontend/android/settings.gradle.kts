pluginManagement {
    val flutterSdkPath =
        run {
            val properties = java.util.Properties()
            file("local.properties").inputStream().use { properties.load(it) }
            val flutterSdkPath = properties.getProperty("flutter.sdk")
            require(flutterSdkPath != null) { "flutter.sdk not set in local.properties" }
            flutterSdkPath
        }

    includeBuild("$flutterSdkPath/packages/flutter_tools/gradle")

    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}

plugins {
    id("dev.flutter.flutter-plugin-loader") version "1.0.0"
    id("com.android.application") version "9.3.1" apply false
    id("org.jetbrains.kotlin.android") version "2.4.20" apply false
}

include(":app")

// SPEC-003 / ADR-033: the native pose engine is opt-in, so no build needs libyuv or the models
// unless it is asked for. -Party.poseTrial=true includes the engine; -Party.poseSpike=true also
// includes the spike (ADR-010), its instrumentation tests, which are never part of app builds.
val poseSpike = providers.gradleProperty("arty.poseSpike").orNull == "true"
if (poseSpike || providers.gradleProperty("arty.poseTrial").orNull == "true") {
    include(":pose_engine")
}
if (poseSpike) {
    include(":pose_spike")
}
