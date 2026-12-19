# Keep Retrofit & Gson API models
-keep class com.remotebhi.app.data.api.** { *; }
-keepattributes Signature, *Annotation*
-keepclassmembers,allowobfuscation class * {
    @com.google.gson.annotations.SerializedName <fields>;
}

# Keep WebRTC classes
-keep class org.webrtc.** { *; }
-dontwarn org.webrtc.**

# Keep Google Sign-In
-keep class com.google.android.gms.auth.** { *; }
-dontwarn com.google.android.gms.**

# Keep Accessibility & Foreground Service
-keep class com.remotebhi.app.accessibility.** { *; }
-keep class com.remotebhi.app.capture.** { *; }
