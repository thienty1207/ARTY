import groovy.json.JsonSlurper
import java.security.MessageDigest
import java.util.Properties

// SPEC-003 / ADR-033: reads a clip frame by frame and runs MediaPipe Pose Landmarker on the regions
// Dart asks for. settings.gradle.kts includes it only with -Party.poseTrial=true or
// -Party.poseSpike=true.
plugins {
    id("com.android.library")
    id("org.jetbrains.kotlin.android")
}

val repository = rootProject.projectDir.resolve("../..")

// libyuv at the pinned revision (ADR-028).
val libyuvDir = providers.gradleProperty("arty.libyuvDir").orNull?.let { file(it) }
    ?: repository.resolve("third_party/libyuv")
if (!libyuvDir.resolve("include/libyuv.h").isFile) {
    throw GradleException(
        "The pose engine needs libyuv's sources, which are not in Git. Run in the repository: " +
            "uv run --no-project python scripts/prepare_libyuv.py",
    )
}

/** Packs exactly the registered models, checked, and their registry. */
abstract class PackPoseModels : DefaultTask() {
    @get:InputFile
    @get:PathSensitive(PathSensitivity.NONE)
    abstract val registry: RegularFileProperty

    @get:InputFiles
    @get:PathSensitive(PathSensitivity.NAME_ONLY)
    abstract val models: ConfigurableFileCollection

    @get:OutputDirectory
    abstract val output: DirectoryProperty

    @TaskAction
    fun pack() {
        val target = output.get().asFile
        target.deleteRecursively()
        target.mkdirs()
        val registered = (JsonSlurper().parse(registry.get().asFile) as Map<*, *>)["models"] as List<*>
        registered.forEach { entry ->
            val model = entry as Map<*, *>
            val name = model["file_name"] as String
            val bytes = models.files.firstOrNull { it.name == name && it.isFile }?.readBytes()
                ?: throw GradleException(
                    "The pose engine needs the model $name, which is not in Git. Run in the repository: " +
                        "uv run --no-project python scripts/prepare_pose_models.py",
                )
            val digest = MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }
            if (bytes.size.toLong() != (model["size_bytes"] as Number).toLong() || digest != model["sha256"]) {
                throw GradleException("The model $name is not the one in model_registry.json: fetch it again.")
            }
            target.resolve(name).writeBytes(bytes)
        }
        registry.get().asFile.copyTo(target.resolve("model_registry.json"))
    }
}

val packPoseModels = tasks.register<PackPoseModels>("packPoseModels") {
    registry = repository.resolve("backend/app/modules/pose/model_registry.json")
    models.from(fileTree(repository.resolve("models/pose")) { include("*.task") })
    output = layout.buildDirectory.dir("generated/poseModels")
}

android {
    namespace = "app.arty.pose"
    compileSdk = 36
    ndkVersion = "28.2.13676358"
    defaultConfig {
        minSdk = 24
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
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

androidComponents {
    onVariants { variant ->
        variant.sources.assets?.addGeneratedSourceDirectory(packPoseModels) { it.output }
    }
}

kotlin {
    compilerOptions {
        jvmTarget = org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17
    }
}

// The generated bridge names Flutter's channel classes; the app brings them.
val flutterSdk = Properties().run {
    rootProject.file("local.properties").inputStream().use { load(it) }
    getProperty("flutter.sdk")
}

dependencies {
    compileOnly(files("$flutterSdk/bin/cache/artifacts/engine/android-x64/flutter.jar"))
    // Same MediaPipe release as the Python reference (backend/uv.lock); PoseModels.kt names it.
    implementation("com.google.mediapipe:tasks-vision:1.4.0")
    // Reads the H.264/HEVC parameter set's pixel aspect ratio; the version video_player uses.
    implementation("androidx.media3:media3-container:1.9.2")
}
