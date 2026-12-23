plugins { id("com.android.application"); id("org.jetbrains.kotlin.android") }
android {
    namespace = "app.pladovia"
    compileSdk = 36
    ndkVersion = "28.2.13676358"
    defaultConfig { applicationId = "app.pladovia"; minSdk = 26; targetSdk = 36; versionCode = 1; versionName = "1.0.0"; ndk { abiFilters += "arm64-v8a" } }
    val ks = rootProject.file("../_werkzeuge/test-signing.jks")      // local test key, never the store key
    signingConfigs { if (ks.exists()) create("test") { storeFile = ks; storePassword = "android"; keyAlias = "test"; keyPassword = "android" } }
    buildTypes { release { isMinifyEnabled = true; isShrinkResources = true; proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt")); signingConfig = signingConfigs.findByName("test") }
        create("staging") { initWith(getByName("release")); isMinifyEnabled = false; isShrinkResources = false; matchingFallbacks += "release" } }
    compileOptions { sourceCompatibility = JavaVersion.VERSION_17; targetCompatibility = JavaVersion.VERSION_17 }
    packaging { jniLibs { useLegacyPackaging = false } }
    dependenciesInfo { includeInApk = false; includeInBundle = false }
    lint { abortOnError = false; checkReleaseBuilds = false }
}
kotlin { jvmToolchain(21); compilerOptions { jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17) } }
dependencies { implementation(project(":core")) }
