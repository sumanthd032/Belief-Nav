plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.compose)
    alias(libs.plugins.kotlin.serialization)
}

/**
 * Copies the demo data into the app's assets at build time: the synthetic PJ
 * bundle and one simulated walk from `fixtures/`, so the screens can run the
 * real engine on the phone without a map (S4.3). Nothing is duplicated in
 * the repository.
 */
abstract class CopyDemoAssets : DefaultTask() {
    @get:InputDirectory
    abstract val bundle: DirectoryProperty

    @get:InputFile
    abstract val walk: RegularFileProperty

    @get:OutputDirectory
    abstract val outputDir: DirectoryProperty

    @TaskAction
    fun copy() {
        val out = outputDir.get().asFile
        out.deleteRecursively()
        bundle.get().asFile.copyRecursively(File(out, "demo/bundle"))
        walk.get().asFile.copyTo(File(out, "demo/walk.jsonl"))
    }
}

val demoAssets =
    tasks.register<CopyDemoAssets>("copyDemoAssets") {
        bundle.set(rootProject.layout.projectDirectory.dir("../../fixtures/buildings/pj_sim_worst"))
        walk.set(rootProject.layout.projectDirectory.file("../../fixtures/eventlogs/pj_worst_stairs.jsonl"))
        outputDir.set(layout.buildDirectory.dir("generated/demoAssets"))
    }

androidComponents {
    onVariants { variant ->
        variant.sources.assets?.addGeneratedSourceDirectory(demoAssets, CopyDemoAssets::outputDir)
    }
}

android {
    namespace = "org.beliefnav.app"
    compileSdk = 37

    defaultConfig {
        applicationId = "org.beliefnav.app"
        // Android 11: thermal headroom and the sensor and camera APIs the app uses.
        minSdk = 30
        targetSdk = 37
        versionCode = 1
        versionName = "0.1.0"
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
        // 64-bit ARM phones only, like the A56 (D-0187).
        ndk { abiFilters += "arm64-v8a" }
    }

    // Two apps from one code base (PRODUCT.md §9, D-0186): the visitor app keeps
    // the id; the map-maker app installs beside it and adds capture mode.
    flavorDimensions += "audience"
    productFlavors {
        create("visitor") {
            dimension = "audience"
            buildConfigField("boolean", "MAP_MAKER", "false")
        }
        create("mapmaker") {
            dimension = "audience"
            applicationIdSuffix = ".mapmaker"
            versionNameSuffix = "-mapmaker"
            buildConfigField("boolean", "MAP_MAKER", "true")
        }
    }

    buildTypes {
        // Release-speed code for the device timing tests (T2, T10): not
        // debuggable, signed with the debug key so it installs over USB.
        create("benchmark") {
            initWith(getByName("release"))
            signingConfig = signingConfigs.getByName("debug")
            matchingFallbacks += listOf("release")
            isDebuggable = false
        }
    }

    buildFeatures {
        compose = true
        buildConfig = true
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    testOptions {
        unitTests.all {
            it.useJUnitPlatform()
            // The design tokens test reads the single source of the tokens.
            it.systemProperty("beliefnav.design", rootProject.file("../../design").absolutePath)
            it.systemProperty("beliefnav.fixtures", rootProject.file("../../fixtures").absolutePath)
        }
    }
}

dependencies {
    // The phone engine (pure Kotlin/JVM modules, D-0023).
    implementation(project(":decision"))
    // ARCore session, camera background and capability report (S4.5).
    implementation(project(":ar"))
    // Capture mode: the mapping-session recorder (S4.7).
    implementation(project(":capture"))
    // Server client and map bundles (S10.1).
    implementation(project(":net"))
    implementation(project(":core-map"))

    implementation(platform(libs.androidx.compose.bom))
    implementation(libs.androidx.activity.compose)
    implementation(libs.androidx.compose.material3)
    implementation(libs.androidx.compose.material.icons.core)
    implementation(libs.androidx.compose.ui.tooling.preview)
    implementation(libs.androidx.core.ktx)
    implementation(libs.androidx.navigation.compose)
    implementation(libs.androidx.lifecycle.runtime.compose)
    implementation(libs.androidx.lifecycle.viewmodel.compose)
    implementation(libs.androidx.datastore.preferences)
    implementation(libs.kotlinx.serialization.json)
    debugImplementation(libs.androidx.compose.ui.tooling)

    testImplementation(platform(libs.junit.bom))
    testImplementation(libs.junit.jupiter)
    testRuntimeOnly(libs.junit.platform.launcher)
    testImplementation(libs.kotlinx.coroutines.test)

    // On-device accessibility checks of every screen (S4.4).
    androidTestImplementation(platform(libs.androidx.compose.bom))
    androidTestImplementation(libs.androidx.compose.ui.test.junit4)
    androidTestImplementation(libs.androidx.test.runner)
    androidTestImplementation(libs.androidx.test.ext.junit)
    androidTestImplementation(libs.androidx.compose.ui.test.junit4.accessibility)
    androidTestImplementation(libs.accessibility.test.framework)
    debugImplementation(libs.androidx.compose.ui.test.manifest)
}
