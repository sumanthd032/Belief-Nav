plugins {
    alias(libs.plugins.android.library)
    alias(libs.plugins.kotlin.serialization)
}

// ARCore session, camera modes, camera background and the capability report
// (ARCHITECTURE.md 4.1, docs/06 6, D-0066). Android-only; the engine stays in
// the pure Kotlin/JVM modules.
android {
    namespace = "org.beliefnav.ar"
    compileSdk = 37

    defaultConfig {
        minSdk = 30
        // The report names the SDK it was built with; the catalog is the one source.
        buildConfigField("String", "ARCORE_SDK", "\"${libs.versions.arcore.get()}\"")
    }

    buildFeatures {
        buildConfig = true
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    testOptions {
        unitTests.all {
            it.useJUnitPlatform()
        }
    }
}

dependencies {
    api(libs.arcore)
    // On-device text recognition, Latin model bundled in the app (tests T1 and T3).
    implementation(libs.mlkit.text.recognition)
    // QR codes of building posters (D-0185), bundled model.
    implementation(libs.mlkit.barcode.scanning)
    api(project(":core-frames"))
    api(libs.kotlinx.coroutines.core)
    implementation(libs.kotlinx.serialization.json)
    implementation(libs.androidx.core.ktx)

    testImplementation(platform(libs.junit.bom))
    testImplementation(libs.junit.jupiter)
    testRuntimeOnly(libs.junit.platform.launcher)
}
