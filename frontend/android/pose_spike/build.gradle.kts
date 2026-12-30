// SPEC-003 / ADR-010 spike: Android-native decoding + MediaPipe Pose Landmarker, instrumentation
// tests only. Not part of the app: settings.gradle.kts includes it only with -Party.poseSpike=true.
plugins {
    id("com.android.library")
    id("org.jetbrains.kotlin.android")
}

val repository = rootProject.projectDir.resolve("../..")
val fixtures = providers.gradleProperty("arty.spikeFixtures").orNull
val registryAssets = layout.buildDirectory.dir("generated/spikeAssets")
// libyuv at the pinned revision (ADR-028), fetched by scripts/prepare_libyuv.py.
val libyuvDir = providers.gradleProperty("arty.libyuvDir").orNull?.let { file(it) }
    ?: repository.resolve("third_party/libyuv")
// -Party.spikeRelease=true builds the test APK from the release variant: not debuggable, so ART
// compiles the Kotlin reference as it would in the app.
val releaseTests = providers.gradleProperty("arty.spikeRelease").orNull == "true"
// MediaPipe's usage metrics have no upload backend (ADR-010), so no new event is stored.
// -Party.spikeBackend=true keeps the backend as MediaPipe ships it, to compare against.
val keepBackend = providers.gradleProperty("arty.spikeBackend").orNull == "true"
// -Party.spikeInternet=true lets the test APK use the network, as the app will: only for
// tests/e2e/s003_usage_reports.py, whose emulator finds every named server on this computer.
val mayUseNetwork = providers.gradleProperty("arty.spikeInternet").orNull == "true"

android {
    namespace = "app.arty.posespike"
    compileSdk = 36
    ndkVersion = "28.2.13676358"
    defaultConfig {
        minSdk = 24
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
        ndk {
            abiFilters += listOf("x86_64", "arm64-v8a")
        }
        externalNativeBuild {
            cmake {
                // Optimised in both variants: AGP's debug variant would build libyuv with -O0.
                arguments += listOf("-DCMAKE_BUILD_TYPE=Release", "-DLIBYUV_DIR=${libyuvDir.invariantSeparatorsPath}")
                targets("arty_yuv") // libyuv is linked statically; not its shared library or tools
            }
        }
    }
    externalNativeBuild {
        cmake {
            path = file("src/main/cpp/CMakeLists.txt")
            version = "3.22.1"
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

// Test assets: models (git-ignored, verified again at load), the registry and this run's videos.
// The variant API, because the android {} source sets cannot be typed with android.newDsl=false.
androidComponents {
    onVariants { variant ->
        if (!keepBackend) {
            variant.androidTest?.sources?.manifests?.addStaticManifestFile("src/noBackend/AndroidManifest.xml")
        }
        if (!mayUseNetwork) {
            variant.androidTest?.sources?.manifests?.addStaticManifestFile("src/noInternet/AndroidManifest.xml")
        }
        val assets = variant.androidTest?.sources?.assets ?: return@onVariants
        assets.addStaticSourceDirectory(repository.resolve("models/pose").absolutePath)
        assets.addStaticSourceDirectory(registryAssets.get().asFile.absolutePath)
        if (fixtures != null) assets.addStaticSourceDirectory(file(fixtures).absolutePath)
    }
}

kotlin {
    compilerOptions {
        jvmTarget = org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17
    }
}

val copyPoseRegistry = tasks.register<Copy>("copyPoseRegistry") {
    from(repository.resolve("backend/app/modules/pose/model_registry.json"))
    into(registryAssets)
}
tasks.configureEach {
    if (name.startsWith("merge") && name.endsWith("AndroidTestAssets")) {
        // AGP does not track these static source directories: without this, changed videos or
        // registry are not packed again.
        inputs.files(copyPoseRegistry)
        if (fixtures != null) inputs.dir(file(fixtures))
    }
}

// ADR-010 experiment: build without MediaPipe's usage-metrics upload backend.
if (providers.gradleProperty("arty.spikeNoTelemetry").orNull == "true") {
    configurations.configureEach {
        exclude(group = "com.google.android.datatransport", module = "transport-backend-cct")
    }
}

dependencies {
    // Same MediaPipe release as the Python reference (backend/uv.lock).
    androidTestImplementation("com.google.mediapipe:tasks-vision:1.4.0")
    // Reads the H.264/HEVC parameter set's pixel aspect ratio; the version video_player uses.
    androidTestImplementation("androidx.media3:media3-container:1.9.2")
    androidTestImplementation("androidx.test:runner:1.7.0")
    androidTestImplementation("androidx.test.ext:junit:1.3.0")
}
