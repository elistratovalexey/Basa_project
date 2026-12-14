plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

val basaVer: Pair<String, Int> = run {
    val f = rootProject.file("version.json")
    if (f.exists()) {
        try {
            @Suppress("UNCHECKED_CAST")
            val m = groovy.json.JsonSlurper().parseText(f.readText()) as Map<*, *>
            val v = (m["version"] as? String) ?: "1.9.0"
            val b = (m["build"] as? Number)?.toInt() ?: 1
            v to b
        } catch (e: Exception) { "1.9.0" to 1 }
    } else {
        val code = System.getenv("VERSION_CODE")?.toIntOrNull() ?: 1
        (System.getenv("VERSION_NAME") ?: "1.9.$code") to code
    }
}

android {
    namespace = "com.elistratov.basaproject"
    compileSdk = 34

    defaultConfig {
        applicationId = "com.elistratov.basaproject"
        minSdk = 24
        targetSdk = 34
        versionCode = basaVer.second
        versionName = basaVer.first
    }

    signingConfigs {
        getByName("debug") {
            val ksPath = System.getenv("KEYSTORE_FILE")
            if (ksPath != null && file(ksPath).exists()) {
                storeFile = file(ksPath)
                storePassword = System.getenv("KEYSTORE_PASSWORD")
                keyAlias = "basa"
                keyPassword = System.getenv("KEYSTORE_PASSWORD")
            }
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
    buildFeatures { viewBinding = true }
}

dependencies {
    implementation("androidx.core:core-ktx:1.12.0")
    implementation("androidx.appcompat:appcompat:1.6.1")
    implementation("com.google.android.material:material:1.11.0")
    implementation("androidx.constraintlayout:constraintlayout:2.1.4")
    implementation("androidx.recyclerview:recyclerview:1.3.2")
    implementation("androidx.viewpager2:viewpager2:1.0.0")
    implementation("com.squareup.okhttp3:okhttp:4.12.0")
    implementation("com.journeyapps:zxing-android-embedded:4.3.0")
}