plugins {
    alias(libs.plugins.kotlin.jvm)
}

dependencies {
    api(project(":belief"))
    api(project(":routing"))
}
