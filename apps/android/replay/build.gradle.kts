plugins {
    alias(libs.plugins.kotlin.jvm)
    alias(libs.plugins.kotlin.serialization)
    application
}

dependencies {
    implementation(project(":decision"))
    implementation(project(":net"))
}

application {
    mainClass = "org.beliefnav.replay.MainKt"
    applicationName = "replay"
    applicationDefaultJvmArgs = listOf("-Xmx512m")
}
