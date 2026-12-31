plugins {
    id("com.android.application")
    // The Flutter Gradle Plugin must be applied after the Android and Kotlin Gradle plugins.
    id("dev.flutter.flutter-gradle-plugin")
}

// SPEC-003 / ADR-033: the native pose session is in the app only with -Party.poseTrial=true, and
// never in a release build. MainActivity calls registerPoseSession either way: one of two source
// folders defines it.
val poseTrial = providers.gradleProperty("arty.poseTrial").orNull == "true"

android {
    namespace = "app.arty.arty"
    compileSdk = flutter.compileSdkVersion
    ndkVersion = flutter.ndkVersion

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    defaultConfig {
        // TODO: Specify your own unique Application ID (https://developer.android.com/studio/build/application-id.html).
        applicationId = "app.arty.arty"
        // You can update the following values to match your application needs.
        // For more information, see: https://flutter.dev/to/review-gradle-config.
        // MediaPipe's tasks-vision declares API 28. Only the trial has it, so only the trial is
        // raised; what ARTY supports with the engine is still to be decided.
        minSdk = if (poseTrial) 28 else flutter.minSdkVersion
        targetSdk = flutter.targetSdkVersion
        // Uses the version code from pubspec.yaml. When using split APKs, 1000 * ABI_VERSION
        // is added automatically by Flutter. (https://developer.android.com/studio/build/configure-apk-splits#configure-APK-versions)
        // You can force using the value of versionCode by specifying the `-P force-version-code-ignoring-abi=true`
        // flag during build.
        versionCode = flutter.versionCode
        versionName = flutter.versionName
    }

    sourceSets.getByName("main") {
        java.srcDir(if (poseTrial) "src/poseTrialOn/kotlin" else "src/poseTrialOff/kotlin")
    }

    buildTypes {
        release {
            // TODO: Add your own signing config for the release build.
            // Signing with the debug keys for now, so `flutter run --release` works.
            signingConfig = signingConfigs.getByName("debug")
        }
    }
}

kotlin {
    compilerOptions {
        jvmTarget = org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17
    }
}

flutter {
    source = "../.."
}

// Only these two build types: any other one, release included, has no PoseSessionHost to register
// and does not compile with the trial.
dependencies {
    if (poseTrial) {
        debugImplementation(project(":pose_engine"))
        add("profileImplementation", project(":pose_engine"))
    }
}

// Fails before the first task runs, so nothing of the trial is ever packed for release.
if (poseTrial) {
    gradle.taskGraph.whenReady {
        if (allTasks.any { it.project == project && "Release" in it.name }) {
            throw GradleException(
                "arty.poseTrial is a trial for debug and profile builds (ADR-033). " +
                    "Build the release without -Party.poseTrial=true.",
            )
        }
    }
}
