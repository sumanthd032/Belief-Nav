plugins {
    alias(libs.plugins.kotlin.jvm)
}

dependencies {
    api(project(":core-contracts"))
    api(project(":core-frames"))
}
