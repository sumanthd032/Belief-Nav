pluginManagement {
    repositories {
        google {
            content {
                includeGroupByRegex("com\\.android.*")
                includeGroupByRegex("com\\.google.*")
                includeGroupByRegex("androidx.*")
            }
        }
        gradlePluginPortal()
        mavenCentral()
    }
}

dependencyResolutionManagement {
    repositoriesMode = RepositoriesMode.FAIL_ON_PROJECT_REPOS
    repositories {
        google()
        mavenCentral()
    }
}

rootProject.name = "beliefnav-android"

// Pure Kotlin/JVM modules (no Android imports, D-0023).
include(":core-contracts")
include(":core-frames")
include(":core-map")
include(":belief")
include(":routing")
include(":active")
include(":decision")
include(":net")
include(":replay")

// Android modules need the Android SDK: a local.properties with sdk.dir on a
// developer machine, or BELIEFNAV_ANDROID=1 (with ANDROID_HOME) in CI. The
// JVM-only build and its CI job stay independent of the SDK.
val hasAndroidSdk =
    file("local.properties").let { it.isFile && it.readText().contains("sdk.dir") } ||
        providers.environmentVariable("BELIEFNAV_ANDROID").orNull == "1"
if (hasAndroidSdk) {
    include(":app")
    include(":ar")
    include(":capture")
}
