import org.jetbrains.kotlin.gradle.dsl.JvmTarget
import org.jetbrains.kotlin.gradle.dsl.KotlinJvmProjectExtension

plugins {
    base
    alias(libs.plugins.kotlin.jvm) apply false
    alias(libs.plugins.kotlin.serialization) apply false
    alias(libs.plugins.kotlin.compose) apply false
    alias(libs.plugins.android.application) apply false
    alias(libs.plugins.android.library) apply false
}

// Shared test data (golden frames, payloads, the synthetic building).
val fixturesDir: Directory = layout.projectDirectory.dir("../../fixtures")

// Conventions for every pure Kotlin/JVM module. Bytecode and JDK API level
// stay at 17 so the same modules run on Android.
subprojects {
    pluginManager.withPlugin("org.jetbrains.kotlin.jvm") {
        extensions.configure<JavaPluginExtension> {
            sourceCompatibility = JavaVersion.VERSION_17
            targetCompatibility = JavaVersion.VERSION_17
        }
        extensions.configure<KotlinJvmProjectExtension> {
            compilerOptions {
                jvmTarget = JvmTarget.JVM_17
                freeCompilerArgs.add("-Xjdk-release=17")
                allWarningsAsErrors = true
            }
        }
        dependencies {
            "testImplementation"(platform(libs.junit.bom))
            "testImplementation"(libs.junit.jupiter)
            "testRuntimeOnly"(libs.junit.platform.launcher)
        }
        tasks.withType<Test>().configureEach {
            useJUnitPlatform()
            maxHeapSize = "512m"
            systemProperty("beliefnav.fixtures", fixturesDir.asFile.absolutePath)
            inputs
                .dir(fixturesDir)
                .withPathSensitivity(PathSensitivity.RELATIVE)
                .withPropertyName("fixtures")
        }
    }
}

// ktlint runs as its command-line tool, pinned in the version catalog.
val ktlint: Configuration = configurations.create("ktlint")

dependencies {
    ktlint(libs.ktlint.cli) {
        attributes {
            attribute(Bundling.BUNDLING_ATTRIBUTE, objects.named(Bundling.EXTERNAL))
        }
    }
}

val ktlintSources = listOf("**/src/**/*.kt", "**/*.kts", "!**/build/**")

// ktlint embeds an older Kotlin compiler that still calls sun.misc.Unsafe.
val ktlintJvmArgs = listOf("--sun-misc-unsafe-memory-access=allow")

val ktlintCheck =
    tasks.register<JavaExec>("ktlintCheck") {
        group = LifecycleBasePlugin.VERIFICATION_GROUP
        description = "Checks Kotlin code style with ktlint."
        classpath = ktlint
        mainClass = "com.pinterest.ktlint.Main"
        jvmArgs(ktlintJvmArgs)
        args(ktlintSources)
        mustRunAfter("ktlintFormat")
    }

tasks.register<JavaExec>("ktlintFormat") {
    group = "formatting"
    description = "Fixes Kotlin code style with ktlint."
    classpath = ktlint
    mainClass = "com.pinterest.ktlint.Main"
    jvmArgs(ktlintJvmArgs + "--add-opens=java.base/java.lang=ALL-UNNAMED")
    args(listOf("-F") + ktlintSources)
}

tasks.check {
    dependsOn(ktlintCheck)
}
