plugins {
    alias(libs.plugins.kotlin.jvm)
    application
}

dependencies {
    implementation(project(":decision"))
}

application {
    mainClass = "org.beliefnav.replay.MainKt"
    applicationName = "replay"
    applicationDefaultJvmArgs = listOf("-Xmx512m")
}
