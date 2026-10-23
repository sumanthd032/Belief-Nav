plugins {
    alias(libs.plugins.kotlin.jvm)
}

dependencies {
    api(project(":core-contracts"))
    api(libs.okhttp)
    testImplementation(libs.okhttp.mockwebserver3)
    testImplementation(libs.okhttp.tls)
}
