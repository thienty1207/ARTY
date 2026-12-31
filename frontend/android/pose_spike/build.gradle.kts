// SPEC-003 / ADR-010 spike: the reference extractor on top of pose_engine, and the instrumentation
// tests of both. Not part of the app: settings.gradle.kts includes it only with -Party.poseSpike=true.
plugins {
    id("com.android.library")
    id("org.jetbrains.kotlin.android")
}

val fixtures = providers.gradleProperty("arty.spikeFixtures").orNull
// -Party.spikeRelease=true builds the test APK from the release variant: not debuggable, so ART
// compiles the Kotlin reference as it would in the app.
val releaseTests = providers.gradleProperty("arty.spikeRelease").orNull == "true"
// MediaPipe's usage metrics have no upload backend (ADR-010): pose_engine's manifest removes it.
// -Party.spikeBackend=true keeps the backend as MediaPipe ships it, to compare against.
val keepBackend = providers.gradleProperty("arty.spikeBackend").orNull == "true"
// -Party.spikeInternet=true lets the test APK use the network, as the app will: only for
// tests/e2e/s003_usage_reports.py, whose emulator finds every named server on this computer.
val mayUseNetwork = providers.gradleProperty("arty.spikeInternet").orNull == "true"

android {
    namespace = "app.arty.posespike"
    compileSdk = 36
    defaultConfig {
        minSdk = 24
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
        ndk {
            abiFilters += listOf("x86_64", "arm64-v8a")
        }
    }
    if (releaseTests) {
        testBuildType = "release"
        buildTypes {
            getByName("release") {
                signingConfig = signingConfigs.getByName("debug")
            }
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    androidResources {
        noCompress += listOf("task", "mp4", "mov")
    }
}

// Test assets: this run's videos; pose_engine brings the models and their registry.
// The variant API, because the android {} source sets cannot be typed with android.newDsl=false.
androidComponents {
    onVariants { variant ->
        if (keepBackend) {
            variant.androidTest?.sources?.manifests?.addStaticManifestFile("src/withBackend/AndroidManifest.xml")
        }
        if (!mayUseNetwork) {
            variant.androidTest?.sources?.manifests?.addStaticManifestFile("src/noInternet/AndroidManifest.xml")
        }
        if (fixtures != null) {
            variant.androidTest?.sources?.assets?.addStaticSourceDirectory(file(fixtures).absolutePath)
        }
    }
}

kotlin {
    compilerOptions {
        jvmTarget = org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17
    }
}

tasks.configureEach {
    if (fixtures != null && name.startsWith("merge") && name.endsWith("AndroidTestAssets")) {
        // AGP does not track this static source directory: without this, changed videos are not
        // packed again.
        inputs.dir(file(fixtures))
    }
}

// ADR-010 experiment: build without MediaPipe's usage-metrics upload backend.
if (providers.gradleProperty("arty.spikeNoTelemetry").orNull == "true") {
    configurations.configureEach {
        exclude(group = "com.google.android.datatransport", module = "transport-backend-cct")
    }
}

dependencies {
    androidTestImplementation(project(":pose_engine"))
    // The extractor and the tests call the model themselves; the release pose_engine uses.
    androidTestImplementation("com.google.mediapipe:tasks-vision:1.4.0")
    androidTestImplementation("androidx.test:runner:1.7.0")
    androidTestImplementation("androidx.test.ext:junit:1.3.0")
}
