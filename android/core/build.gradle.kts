// The parts that must match the Windows app exactly (where keywords, labels, dates and the edit mark are
// stored; the rename pattern; the photo-edit maths). Plain Kotlin, so it's tested without a phone.
plugins {
    id("org.jetbrains.kotlin.jvm")
}

java {
    sourceCompatibility = JavaVersion.VERSION_17
    targetCompatibility = JavaVersion.VERSION_17
}

kotlin {
    compilerOptions { jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17) }
}

dependencies {
    // Blur background's subject finder: the PC's ONNX Runtime here (and in the tests); the app brings Android's,
    // which has the same classes.
    compileOnly("com.microsoft.onnxruntime:onnxruntime:1.20.0")
    testImplementation("com.microsoft.onnxruntime:onnxruntime:1.20.0")
    testImplementation(kotlin("test"))
}

tasks.test {
    useJUnitPlatform()
}
