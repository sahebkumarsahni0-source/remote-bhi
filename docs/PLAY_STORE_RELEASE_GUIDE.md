# Remote Bhi — Google Play Store Release Guide (v1.1.0)

## 1. Release Signing Keystore Setup
1. Generate an upload keystore (keep it safe & backed up):
   ```powershell
   keytool -genkey -v -keystore remote-bhi-upload.jks -keyalg RSA -keysize 2048 -validity 10000 -alias remotebhi
   ```
2. Create `android-app/keystore.properties`:
   ```properties
   storeFile=remote-bhi-upload.jks
   storePassword=YOUR_STORE_PASSWORD
   keyAlias=remotebhi
   keyPassword=YOUR_KEY_PASSWORD
   ```
3. Build the signed Play Store App Bundle (`.aab`):
   ```powershell
   $env:JAVA_HOME = "C:\Program Files\Android\Android Studio\jbr"
   cd "C:\Users\saheb kumar\Downloads\remote_bhi_final\remote_bhi\android-app"
   .\gradlew.bat bundleRelease
   ```
   Output: `app\build\outputs\bundle\release\app-release.aab`

## 2. Google Sign-In Account Picker Setup
1. Open [Google Cloud Console -> APIs & Services -> Credentials](https://console.cloud.google.com/apis/credentials).
2. Create an **OAuth 2.0 Client ID (Web Application)** and copy its Client ID.
3. Also create an **OAuth 2.0 Client ID (Android)** with package name `com.remotebhi.app` and your debug/release **SHA-1** fingerprint.
4. Add this line to `android-app/gradle.properties`:
   ```properties
   GOOGLE_WEB_CLIENT_ID=YOUR_WEB_CLIENT_ID.apps.googleusercontent.com
   ```
5. Optionally set `GOOGLE_OAUTH_CLIENT_ID` in Render (`remote-bhi-backend` Environment) to the exact same Web Client ID.

## 3. Google Play Accessibility API Declaration (Required)
In Play Console -> **App content -> Accessibility API**:
- **Does your app use AccessibilityService API?** Yes.
- **Purpose:** Remote Bhi is a consent-first remote technical support app. The `AccessibilityService` is used **only** to dispatch user-consented tap and swipe gestures when a user explicitly shares their screen and enables remote control during an active support session.
- **Prominent Disclosure:** Shown in-app via `AccessibilityDisclosureDialog` before directing the user to Android Accessibility settings.
- **Short Demo Video:** Record a 30-second video showing: (1) App opens -> Disclosure popup appears, (2) User taps "Allow in Settings" and enables Remote Bhi, (3) Host accepts incoming connection consent + MediaProjection prompt, (4) Persistent notification with "Stop Sharing" stays visible.

## 4. Foreground Service Declaration (`mediaProjection`)
In Play Console -> **App content -> Foreground service permissions**:
- Type: `mediaProjection`
- Description: Streams live screen video only after explicit user consent via Android's MediaProjection dialog, with a persistent notification and instant **Stop Sharing** button.

## 5. Data Safety Form Answers
- **Email / Name:** Collected for account authentication, session history, and subscription management (encrypted in transit via HTTPS).
- **Financial / Payment Info:** Processed via Razorpay (UPI/Cards/Netbanking); Remote Bhi stores only order/invoice IDs, never card numbers or UPI PINs.
- **Account Deletion:** Supported in-app under **Drawer -> Profile -> Delete Account (DPDP Act)**.
- **Privacy Policy URL:** Host your Privacy Policy HTML/page publicly and enter its URL in Play Console.
