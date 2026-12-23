// SPEC-003 / ADR-010 spike: Android-native decoding + MediaPipe Pose Landmarker, instrumentation
// tests only. Not part of the app: settings.gradle.kts includes it only with -Party.poseSpike=true.
plugins {
    id("com.android.library")
    id("org.jetbrains.kotlin.android")
}

val repository = rootProject.projectDir.resolve("../..")
val fixtures = providers.gradleProperty("arty.spikeFixtures").orNull
val registryAssets = layout.buildDirectory.dir("generated/spikeAssets")

android {
    namespace = "app.arty.posespike"
    compileSdk = 36
    defaultConfig {
        minSdk = 24
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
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
    androidTestImplementation("androidx.test:runner:1.7.0")
    androidTestImplementation("androidx.test.ext:junit:1.3.0")
}
