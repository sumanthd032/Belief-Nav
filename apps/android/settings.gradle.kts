pluginManagement {
    repositories {
        gradlePluginPortal()
        mavenCentral()
    }
}

dependencyResolutionManagement {
    repositoriesMode = RepositoriesMode.FAIL_ON_PROJECT_REPOS
    repositories {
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
include(":replay")
