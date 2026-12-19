package com.remotebhi.app.ui.screens

import android.annotation.SuppressLint
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.provider.Settings
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import android.app.Activity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import com.google.android.gms.auth.api.signin.GoogleSignIn
import com.google.android.gms.auth.api.signin.GoogleSignInOptions
import com.google.android.gms.common.api.ApiException
import com.remotebhi.app.BuildConfig
import com.remotebhi.app.data.api.*
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

@SuppressLint("HardwareIds")
private fun getDeviceUuid(context: android.content.Context): String {
    return Settings.Secure.getString(context.contentResolver, Settings.Secure.ANDROID_ID)
        ?: "android-${Build.MODEL.hashCode()}"
}

@Composable
fun SplashScreen(onFinished: () -> Unit) {
    LaunchedEffect(Unit) {
        delay(800)
        onFinished()
    }
    Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            Text(
                "Remote Bhi",
                style = MaterialTheme.typography.headlineLarge,
                fontWeight = FontWeight.Bold,
                color = MaterialTheme.colorScheme.primary,
            )
            Spacer(Modifier.height(8.dp))
            Text("Secure Remote Support", style = MaterialTheme.typography.bodyMedium)
        }
    }
}

@Composable
fun WelcomeScreen(onLoginClick: () -> Unit, onRegisterClick: () -> Unit) {
    Column(modifier = Modifier.fillMaxSize().padding(24.dp), verticalArrangement = Arrangement.Center) {
        Text(
            "Welcome to Remote Bhi",
            style = MaterialTheme.typography.headlineMedium,
            fontWeight = FontWeight.Bold,
            color = MaterialTheme.colorScheme.primary,
        )
        Spacer(Modifier.height(8.dp))
        Text("Consent-first Android-to-Android screen sharing, remote guidance, and secure file transfer.")
        Spacer(Modifier.height(24.dp))
        Button(onClick = onLoginClick, modifier = Modifier.fillMaxWidth()) { Text("Login") }
        Spacer(Modifier.height(12.dp))
        OutlinedButton(onClick = onRegisterClick, modifier = Modifier.fillMaxWidth()) { Text("Create Account") }
    }
}

@Composable
fun RegisterScreen(
    onRegistered: (token: String, refreshToken: String, deviceId: String, email: String, isAdminFree: Boolean) -> Unit,
    onBack: () -> Unit,
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var serverUrl by remember { mutableStateOf(ApiClient.getSavedServerUrl(context)) }
    var email by remember { mutableStateOf("") }
    var fullName by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var consent by remember { mutableStateOf(false) }
    var loading by remember { mutableStateOf(false) }
    var errorMsg by remember { mutableStateOf<String?>(null) }

    Column(
        modifier = Modifier.fillMaxSize().padding(24.dp).verticalScroll(rememberScrollState()),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Text("Register", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
        OutlinedTextField(value = fullName, onValueChange = { fullName = it }, label = { Text("Full Name") }, modifier = Modifier.fillMaxWidth())
        OutlinedTextField(value = email, onValueChange = { email = it }, label = { Text("Email") }, modifier = Modifier.fillMaxWidth())
        OutlinedTextField(
            value = password,
            onValueChange = { password = it },
            label = { Text("Password") },
            visualTransformation = PasswordVisualTransformation(),
            modifier = Modifier.fillMaxWidth(),
        )
        Row(verticalAlignment = Alignment.CenterVertically) {
            Checkbox(checked = consent, onCheckedChange = { consent = it })
            Text("I agree to the Privacy Policy & DPDP Act data terms.")
        }
        if (!errorMsg.isNullOrBlank()) {
            Text(errorMsg!!, color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall)
        }
        Button(
            onClick = {
                scope.launch {
                    loading = true
                    errorMsg = null
                    runCatching {
                        val cleanUrl = ApiClient.saveServerUrl(context, serverUrl)
                        val api = ApiClient.create(cleanUrl)
                        val resp = api.registerEmail(EmailRegisterRequest(email.trim(), password, fullName.trim(), true))
                        if (!resp.isSuccessful || resp.body() == null) {
                            error("Registration failed (${resp.code()}): ${resp.errorBody()?.string() ?: ""}")
                        }
                        val auth = resp.body()!!
                        val token = auth.tokens.access
                        val devResp = api.registerDevice(
                            "Bearer $token",
                            DeviceRegisterRequest(getDeviceUuid(context), Build.MODEL, Build.VERSION.RELEASE),
                        )
                        val devId = devResp.body()?.id ?: error("Device registration failed (${devResp.code()})")
                        val isAdmin = auth.user?.is_staff == true || auth.user?.role in listOf("ADMIN", "SUPER_ADMIN")
                        onRegistered(token, auth.tokens.refresh, devId, auth.user?.email ?: email.trim(), isAdmin)
                    }.onFailure { err ->
                        errorMsg = err.message ?: "Could not connect to server"
                    }
                    loading = false
                }
            },
            enabled = consent && email.isNotBlank() && password.length >= 6 && !loading,
            modifier = Modifier.fillMaxWidth(),
        ) { Text(if (loading) "Creating Account..." else "Create Account") }
        TextButton(onClick = onBack) { Text("Back") }
    }
}

@Composable
fun LoginScreen(
    onLoggedIn: (token: String, refreshToken: String, deviceId: String, email: String, isAdminFree: Boolean) -> Unit,
    onForgotPassword: () -> Unit,
    onBack: () -> Unit,
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var serverUrl by remember { mutableStateOf(ApiClient.getSavedServerUrl(context)) }
    var identifier by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var loading by remember { mutableStateOf(false) }
    var errorMsg by remember { mutableStateOf<String?>(null) }

    Column(
        modifier = Modifier.fillMaxSize().padding(24.dp).verticalScroll(rememberScrollState()),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Text("Login", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
        OutlinedTextField(
            value = identifier,
            onValueChange = { identifier = it },
            label = { Text("Email or Mobile Number") },
            modifier = Modifier.fillMaxWidth(),
        )
        OutlinedTextField(
            value = password,
            onValueChange = { password = it },
            label = { Text("Password") },
            visualTransformation = PasswordVisualTransformation(),
            modifier = Modifier.fillMaxWidth(),
        )
        if (!errorMsg.isNullOrBlank()) {
            Text(errorMsg!!, color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall)
        }
        Button(
            onClick = {
                scope.launch {
                    loading = true
                    errorMsg = null
                    runCatching {
                        val cleanUrl = ApiClient.saveServerUrl(context, serverUrl)
                        val api = ApiClient.create(cleanUrl)
                        val uuid = getDeviceUuid(context)
                        val resp = api.login(LoginRequest(identifier.trim(), password, uuid))
                        if (!resp.isSuccessful || resp.body() == null) {
                            error("Login failed (${resp.code()}): Invalid email/phone or password")
                        }
                        val auth = resp.body()!!
                        val token = auth.tokens.access
                        val devResp = api.registerDevice(
                            "Bearer $token",
                            DeviceRegisterRequest(uuid, Build.MODEL, Build.VERSION.RELEASE),
                        )
                        val devId = devResp.body()?.id ?: error("Device registration failed (${devResp.code()})")
                        val isAdmin = auth.user?.is_staff == true || auth.user?.role in listOf("ADMIN", "SUPER_ADMIN")
                        onLoggedIn(token, auth.tokens.refresh, devId, auth.user?.email ?: identifier.trim(), isAdmin)
                    }.onFailure { err ->
                        errorMsg = err.message ?: "Server is waking up or unreachable. Please wait 20 seconds and retry."
                    }
                    loading = false
                }
            },
            enabled = identifier.isNotBlank() && password.isNotBlank() && !loading,
            modifier = Modifier.fillMaxWidth(),
        ) { Text(if (loading) "Signing In..." else "Sign In") }
        val googleLauncher = rememberLauncherForActivityResult(
            ActivityResultContracts.StartActivityForResult()
        ) { result ->
            if (result.resultCode == Activity.RESULT_OK) {
                val task = GoogleSignIn.getSignedInAccountFromIntent(result.data)
                runCatching {
                    val account = task.getResult(ApiException::class.java)
                    val idToken = account.idToken
                    if (idToken.isNullOrBlank()) {
                        error("Google Sign-In requires GOOGLE_WEB_CLIENT_ID configured in gradle.properties.")
                    }
                    scope.launch {
                        loading = true
                        errorMsg = null
                        runCatching {
                            val cleanUrl = ApiClient.saveServerUrl(context, serverUrl)
                            val api = ApiClient.create(cleanUrl)
                            val uuid = getDeviceUuid(context)
                            val resp = api.googleLogin(GoogleLoginRequest(idToken, account.displayName, uuid))
                            if (!resp.isSuccessful || resp.body() == null) {
                                error("Google login failed (${resp.code()}): ${resp.errorBody()?.string() ?: ""}")
                            }
                            val auth = resp.body()!!
                            val token = auth.tokens.access
                            val devResp = api.registerDevice(
                                "Bearer $token",
                                DeviceRegisterRequest(uuid, Build.MODEL, Build.VERSION.RELEASE),
                            )
                            val devId = devResp.body()?.id ?: error("Device registration failed (${devResp.code()})")
                            val isAdmin = auth.user?.is_staff == true || auth.user?.role in listOf("ADMIN", "SUPER_ADMIN")
                            onLoggedIn(token, auth.tokens.refresh, devId, auth.user?.email ?: account.email ?: "", isAdmin)
                        }.onFailure { err -> errorMsg = err.message ?: "Google sign-in failed" }
                        loading = false
                    }
                }.onFailure { err ->
                    errorMsg = err.message ?: "Google account selection failed"
                }
            }
        }

        OutlinedButton(
            onClick = {
                val webClientId = BuildConfig.GOOGLE_WEB_CLIENT_ID
                val gsoBuilder = GoogleSignInOptions.Builder(GoogleSignInOptions.DEFAULT_SIGN_IN)
                    .requestEmail()
                if (webClientId.isNotBlank()) {
                    gsoBuilder.requestIdToken(webClientId)
                }
                val client = GoogleSignIn.getClient(context, gsoBuilder.build())
                googleLauncher.launch(client.signInIntent)
            },
            enabled = !loading,
            modifier = Modifier.fillMaxWidth(),
        ) {
            Text("Continue with Google")
        }

        Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            TextButton(onClick = onForgotPassword) { Text("Forgot Password?") }
            TextButton(onClick = onBack) { Text("Back") }
        }
    }
}

@Composable
fun OtpVerificationScreen(onVerified: () -> Unit, onBack: () -> Unit) {
    var otp by remember { mutableStateOf("") }
    Column(modifier = Modifier.fillMaxSize().padding(24.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text("OTP Verification", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
        Text("Enter the 6-digit OTP sent to your registered mobile/email (expires in 5 minutes).")
        OutlinedTextField(value = otp, onValueChange = { if (it.length <= 6) otp = it }, label = { Text("6-Digit OTP") }, modifier = Modifier.fillMaxWidth())
        Button(onClick = onVerified, enabled = otp.length == 6, modifier = Modifier.fillMaxWidth()) { Text("Verify OTP") }
        TextButton(onClick = onBack) { Text("Back") }
    }
}

@Composable
fun GenerateCodeScreen(
    serverUrl: String,
    accessToken: String,
    deviceId: String,
    onIncomingRequest: (sessionId: String, requesterLabel: String) -> Unit,
    onBack: () -> Unit,
) {
    val scope = rememberCoroutineScope()
    var code by remember { mutableStateOf("------") }
    var statusMsg by remember { mutableStateOf("Generating live 6-digit code...") }
    var refreshTrigger by remember { mutableStateOf(0) }

    LaunchedEffect(refreshTrigger) {
        statusMsg = "Generating live 6-digit code..."
        runCatching {
            val api = ApiClient.create(serverUrl)
            val resp = api.generateCode("Bearer $accessToken", GenerateCodeRequest(deviceId))
            if (resp.isSuccessful && resp.body() != null) {
                code = resp.body()!!.code
                statusMsg = "Share this code. Waiting for partner to connect..."
            } else {
                statusMsg = "Error generating code (${resp.code()})"
            }
        }.onFailure { err ->
            statusMsg = "Connection error: ${err.message}"
        }
    }

    LaunchedEffect(code) {
        if (code.contains("-")) return@LaunchedEffect
        val api = ApiClient.create(serverUrl)
        while (true) {
            delay(2500)
            val pending = runCatching { api.getPendingRequests("Bearer $accessToken") }.getOrNull()
            val req = pending?.body()?.firstOrNull()
            if (req != null) {
                onIncomingRequest(req.id, req.helper_email ?: "Remote Bhi User")
                break
            }
        }
    }

    Column(
        modifier = Modifier.fillMaxSize().padding(24.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Text("Your Temporary Code", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
        Card(modifier = Modifier.fillMaxWidth()) {
            Column(modifier = Modifier.padding(24.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                Text(code, style = MaterialTheme.typography.displayMedium, fontWeight = FontWeight.Bold, color = MaterialTheme.colorScheme.primary)
                Spacer(Modifier.height(6.dp))
                Text("Single-use • Valid for 5 minutes")
            }
        }
        Text(statusMsg, style = MaterialTheme.typography.bodySmall)
        OutlinedButton(onClick = { refreshTrigger++ }, modifier = Modifier.fillMaxWidth()) { Text("Generate New Code") }
        TextButton(onClick = onBack) { Text("Back") }
    }
}

@Composable
fun EnterCodeScreen(
    serverUrl: String,
    accessToken: String,
    deviceId: String,
    onConnected: (sessionId: String) -> Unit,
    onOpenSubscriptions: () -> Unit = {},
    onBack: () -> Unit,
) {
    val scope = rememberCoroutineScope()
    var code by remember { mutableStateOf("") }
    var loading by remember { mutableStateOf(false) }
    var statusMsg by remember { mutableStateOf<String?>(null) }
    var needsSubscription by remember { mutableStateOf(false) }
    var trialBanner by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(Unit) {
        runCatching {
            val subResp = ApiClient.create(serverUrl).getCurrentSubscription("Bearer $accessToken")
            val sub = subResp.body()
            if (sub != null) {
                trialBanner = when {
                    sub.is_admin_free_tier -> "Admin Free Access Active"
                    sub.active -> "Active Plan: ${sub.status_label ?: "Subscribed"}"
                    sub.free_trial_remaining > 0 -> "1 Free Trial Available (View + Remote Control)"
                    else -> {
                        needsSubscription = true
                        "Free trial used. Subscription required to view or control."
                    }
                }
            }
        }
    }

    Column(modifier = Modifier.fillMaxSize().padding(24.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text("Connect to a Device", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
        if (!trialBanner.isNullOrBlank()) {
            Text(
                trialBanner!!,
                style = MaterialTheme.typography.bodySmall,
                color = if (needsSubscription) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.primary,
            )
        }
        OutlinedTextField(
            value = code,
            onValueChange = { if (it.length <= 6) code = it.filter { ch -> ch.isDigit() } },
            label = { Text("Enter 6-Digit Code") },
            modifier = Modifier.fillMaxWidth(),
        )
        if (!statusMsg.isNullOrBlank()) {
            Text(
                statusMsg!!,
                style = MaterialTheme.typography.bodySmall,
                color = if (needsSubscription) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.primary,
            )
        }
        if (needsSubscription) {
            Button(
                onClick = onOpenSubscriptions,
                modifier = Modifier.fillMaxWidth(),
            ) { Text("View Subscription Plans") }
        }
        Button(
            onClick = {
                scope.launch {
                    loading = true
                    statusMsg = "Sending connection request..."
                    runCatching {
                        val api = ApiClient.create(serverUrl)
                        val resp = api.requestConnection("Bearer $accessToken", ConnectRequest(code, deviceId))
                        if (resp.code() == 402 || resp.code() == 403) {
                            needsSubscription = true
                            statusMsg = "Your 1 free trial is over. Please buy a subscription plan to continue."
                            loading = false
                            return@launch
                        }
                        if (!resp.isSuccessful || resp.body() == null) {
                            statusMsg = "Invalid or expired code (${resp.code()})"
                            loading = false
                            return@launch
                        }
                        val sid = resp.body()!!.session.id
                        statusMsg = "Waiting for device owner to accept..."
                        for (i in 0 until 60) {
                            delay(1500)
                            val detail = runCatching { api.getSessionDetail("Bearer $accessToken", sid) }.getOrNull()?.body()
                            when (detail?.status) {
                                "ACCEPTED", "ACTIVE" -> {
                                    statusMsg = "Accepted! Opening live screen..."
                                    onConnected(sid)
                                    return@launch
                                }
                                "REJECTED", "ENDED", "TERMINATED" -> {
                                    statusMsg = "Request ${detail.status.lowercase()} by host."
                                    loading = false
                                    return@launch
                                }
                            }
                        }
                        statusMsg = "Timed out waiting for host."
                        loading = false
                    }.onFailure { err ->
                        statusMsg = "Error: ${err.message}"
                        loading = false
                    }
                }
            },
            enabled = code.length == 6 && !loading,
            modifier = Modifier.fillMaxWidth(),
        ) { Text(if (loading) "Waiting..." else "Request Connection") }
        TextButton(onClick = onBack) { Text("Back") }
    }
}

@Composable
fun IncomingRequestScreen(requesterName: String, onAccept: () -> Unit, onReject: () -> Unit) {
    Column(modifier = Modifier.fillMaxSize().padding(24.dp), verticalArrangement = Arrangement.Center) {
        Text("Incoming Connection Request", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
        Spacer(Modifier.height(8.dp))
        Text("$requesterName is requesting to view your screen. Only accept if you trust this person.")
        Spacer(Modifier.height(20.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            OutlinedButton(onClick = onReject, modifier = Modifier.weight(1f)) { Text("Reject") }
            Button(onClick = onAccept, modifier = Modifier.weight(1f)) { Text("Accept") }
        }
    }
}

@Composable
fun FileTransferScreen(onBack: () -> Unit) {
    Column(modifier = Modifier.fillMaxSize().padding(24.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text("Secure File Transfer", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
        Text("Select an image, PDF, or document to send over encrypted HTTPS. Receiver approval is required.")
        Button(onClick = {}, modifier = Modifier.fillMaxWidth()) { Text("Choose File to Send") }
        TextButton(onClick = onBack) { Text("Back") }
    }
}

@Composable
fun SessionHistoryScreen(
    serverUrl: String = "",
    accessToken: String = "",
    onBack: () -> Unit = {},
) {
    var sessions by remember { mutableStateOf<List<SupportSessionResponse>>(emptyList()) }
    var loading by remember { mutableStateOf(true) }
    var errorMsg by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(serverUrl, accessToken) {
        if (serverUrl.isNotBlank() && accessToken.isNotBlank()) {
            loading = true
            runCatching {
                val resp = ApiClient.create(serverUrl).getSessionHistory("Bearer $accessToken")
                if (resp.isSuccessful) {
                    sessions = resp.body().orEmpty()
                } else {
                    errorMsg = "Could not load history (${resp.code()})"
                }
            }.onFailure { errorMsg = it.message }
            loading = false
        } else {
            loading = false
        }
    }

    Column(
        modifier = Modifier.fillMaxSize().padding(20.dp).verticalScroll(rememberScrollState()),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Text("Session History", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
        when {
            loading -> CircularProgressIndicator()
            !errorMsg.isNullOrBlank() -> Text(errorMsg!!, color = MaterialTheme.colorScheme.error)
            sessions.isEmpty() -> Text(
                "No sessions yet. Your remote support sessions will appear here.",
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            else -> sessions.forEach { s ->
                Card(modifier = Modifier.fillMaxWidth()) {
                    Column(modifier = Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                        Text(
                            text = "${s.status} • ${s.resolution_quality ?: "HD"}",
                            fontWeight = FontWeight.Bold,
                            color = MaterialTheme.colorScheme.primary,
                        )
                        Text("Host: ${s.host_email ?: "-"}", style = MaterialTheme.typography.bodySmall)
                        Text("Helper: ${s.helper_email ?: "-"}", style = MaterialTheme.typography.bodySmall)
                        if (!s.created_at.isNullOrBlank()) {
                            Text(s.created_at.take(19).replace("T", " "), style = MaterialTheme.typography.labelSmall)
                        }
                    }
                }
            }
        }
    }
}

@Composable
fun SubscriptionPlansScreen(
    serverUrl: String = "",
    accessToken: String = "",
    onSelectPlan: (String) -> Unit,
    onBack: () -> Unit,
) {
    var statusLine by remember { mutableStateOf("Loading subscription status...") }
    LaunchedEffect(serverUrl, accessToken) {
        if (serverUrl.isNotBlank() && accessToken.isNotBlank()) {
            runCatching {
                val resp = ApiClient.create(serverUrl).getCurrentSubscription("Bearer $accessToken")
                val s = resp.body()
                statusLine = when {
                    s == null -> "1 Free Trial available, then subscription required."
                    s.is_admin_free_tier -> "Admin Account — All Features & Remote Control Free"
                    s.active -> "Active: ${s.status_label ?: "Subscribed"} (Remote Control: ${if (s.has_remote_control) "Yes" else "No"})"
                    s.free_trial_remaining > 0 -> "Free Trial: 1 session left (View + Control)"
                    else -> "Free trial used. Choose a plan below to continue."
                }
            }.onFailure { statusLine = "Could not load status." }
        }
    }

    Column(modifier = Modifier.fillMaxSize().padding(24.dp).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text("Subscription Plans", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
        Text(statusLine, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.primary)
        listOf(
            Triple("FREE", "Free Trial — ₹0", "1 free session (View + Remote Control), then upgrade required"),
            Triple("BASIC", "Basic Plan — ₹99/mo", "30 sessions/mo • Screen viewing • 25 MB files"),
            Triple("PROFESSIONAL", "Professional Plan — ₹199/mo", "150 sessions/mo • HD 720p • 100 MB files"),
            Triple("BUSINESS", "Business Plan — ₹499/mo", "1000 sessions/mo • 10 Agents • 500 MB files"),
            Triple("REMOTE_CONTROL", "Remote Control Pro — ₹999/mo", "2000 sessions/mo • Full Remote Tap/Swipe Control • HD 720p"),
        ).forEach { (tier, title, desc) ->
            Card(modifier = Modifier.fillMaxWidth()) {
                Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text(title, fontWeight = FontWeight.Bold)
                    Text(desc, style = MaterialTheme.typography.bodySmall)
                    if (tier != "FREE") {
                        Button(onClick = { onSelectPlan(tier) }) { Text("Select $tier") }
                    }
                }
            }
        }
        TextButton(onClick = onBack) { Text("Back") }
    }
}

@Composable
fun PaymentScreen(
    serverUrl: String = "",
    accessToken: String = "",
    planTier: String,
    onPaymentSuccess: () -> Unit,
    onBack: () -> Unit,
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var loading by remember { mutableStateOf(false) }
    var orderInfo by remember { mutableStateOf<String?>(null) }
    var createdOrderId by remember { mutableStateOf<String?>(null) }
    var merchantUpiId by remember { mutableStateOf<String?>(null) }
    var paymentLinkUrl by remember { mutableStateOf<String?>(null) }
    var merchantName by remember { mutableStateOf("Remote Bhi") }
    var amountInr by remember {
        mutableStateOf(
            when (planTier) {
                "BASIC" -> "99.00"
                "PROFESSIONAL" -> "199.00"
                "BUSINESS" -> "499.00"
                "REMOTE_CONTROL" -> "999.00"
                else -> "99.00"
            }
        )
    }

    Column(modifier = Modifier.fillMaxSize().padding(24.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text("Razorpay & UPI Checkout", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
        Text("Selected Plan: $planTier (₹$amountInr/mo). Order is created and verified server-side before activation.")
        if (!orderInfo.isNullOrBlank()) {
            Text(orderInfo!!, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.primary)
        }
        Button(
            onClick = {
                scope.launch {
                    loading = true
                    runCatching {
                        val resp = ApiClient.create(serverUrl).checkoutOrder(
                            "Bearer $accessToken",
                            CheckoutOrderRequest(tier = planTier, payment_method = "UPI"),
                        )
                        if (resp.isSuccessful) {
                            val oid = resp.body()?.payment?.get("razorpay_order_id")?.toString() ?: "order_rb"
                            val amt = resp.body()?.payment?.get("amount_inr")?.toString() ?: amountInr
                            val upi = resp.body()?.gateway?.get("merchant_upi_id")?.toString()?.trim().orEmpty()
                            val mName = resp.body()?.gateway?.get("merchant_display_name")?.toString()?.trim().orEmpty()
                            createdOrderId = oid
                            amountInr = amt
                            merchantUpiId = upi.ifBlank { null }
                            paymentLinkUrl = resp.body()?.payment_url?.takeIf { it.isNotBlank() }
                            if (mName.isNotBlank()) merchantName = mName
                            val payErr = resp.body()?.payment_error
                            orderInfo = when {
                                !paymentLinkUrl.isNullOrBlank() -> "Order $oid ready! Tap 'Pay Online (Razorpay Auto-Activate)' below."
                                !payErr.isNullOrBlank() && upi.isNotBlank() -> "Razorpay note: $payErr
Order $oid ready — you can also pay via UPI App ($upi)."
                                !payErr.isNullOrBlank() -> payErr
                                upi.isNotBlank() -> "Order $oid created for ₹$amt. Tap 'Pay via UPI App' below to pay $upi."
                                else -> "Order $oid created. Configure Razorpay keys or UPI ID in Admin Dashboard."
                            }
                        } else {
                            orderInfo = "Checkout error (${resp.code()})"
                        }
                    }.onFailure { orderInfo = "Network error: ${it.message}" }
                    loading = false
                }
            },
            enabled = !loading,
            modifier = Modifier.fillMaxWidth(),
        ) { Text(if (loading) "Creating Order..." else "Create Razorpay / UPI Order") }

        val payUrl = paymentLinkUrl
        if (!payUrl.isNullOrBlank()) {
            Button(
                onClick = {
                    runCatching {
                        context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(payUrl)))
                    }.onFailure {
                        orderInfo = "Could not open browser. Link: $payUrl"
                    }
                },
                modifier = Modifier.fillMaxWidth(),
            ) { Text("Pay ₹$amountInr Online (Razorpay Auto-Activate)") }
        }

        val upi = merchantUpiId
        val oid = createdOrderId
        if (!upi.isNullOrBlank() && !oid.isNullOrBlank()) {
            Button(
                onClick = {
                    val uri = Uri.Builder()
                        .scheme("upi")
                        .authority("pay")
                        .appendQueryParameter("pa", upi)
                        .appendQueryParameter("pn", merchantName)
                        .appendQueryParameter("tr", oid)
                        .appendQueryParameter("tn", "Remote Bhi $planTier Plan")
                        .appendQueryParameter("am", amountInr)
                        .appendQueryParameter("cu", "INR")
                        .build()
                    val intent = Intent(Intent.ACTION_VIEW, uri)
                    runCatching {
                        context.startActivity(Intent.createChooser(intent, "Pay ₹$amountInr via UPI App"))
                    }.onFailure {
                        orderInfo = "No UPI app found. Pay ₹$amountInr manually to $upi (Order: $oid)."
                    }
                },
                modifier = Modifier.fillMaxWidth(),
            ) { Text("Pay ₹$amountInr via UPI App (GPay / PhonePe / Paytm)") }
        }

        OutlinedButton(onClick = onPaymentSuccess, modifier = Modifier.fillMaxWidth()) { Text("Done / Back to Home") }
        TextButton(onClick = onBack) { Text("Back") }
    }
}

@Composable
fun UserProfileScreen(onAccountDeletion: () -> Unit, onBack: () -> Unit) {
    Column(modifier = Modifier.fillMaxSize().padding(24.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text("User Profile", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
        Text("Manage your profile, registered devices, and login history.")
        OutlinedButton(onClick = onAccountDeletion, modifier = Modifier.fillMaxWidth()) { Text("Delete Account (DPDP Act)") }
        TextButton(onClick = onBack) { Text("Back") }
    }
}

@Composable
fun SettingsScreen(
    isDarkTheme: Boolean,
    onToggleDarkTheme: (Boolean) -> Unit,
    onServerUrlUpdated: (String) -> Unit = {},
    onPrivacyPolicy: () -> Unit,
    onHelpSupport: () -> Unit,
    onLogout: () -> Unit = {},
    onBack: () -> Unit,
) {
    val context = LocalContext.current
    var serverUrl by remember { mutableStateOf(ApiClient.getSavedServerUrl(context)) }
    var savedToast by remember { mutableStateOf(false) }

    Column(modifier = Modifier.fillMaxSize().padding(24.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text("Settings", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
        OutlinedTextField(
            value = serverUrl,
            onValueChange = { serverUrl = it; savedToast = false },
            label = { Text("Backend Server URL") },
            modifier = Modifier.fillMaxWidth(),
        )
        Button(
            onClick = {
                val saved = ApiClient.saveServerUrl(context, serverUrl)
                onServerUrlUpdated(saved)
                savedToast = true
            },
            modifier = Modifier.fillMaxWidth(),
        ) { Text(if (savedToast) "Server URL Saved!" else "Save Server URL") }

        Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
            Text("Dark Theme")
            Switch(checked = isDarkTheme, onCheckedChange = onToggleDarkTheme)
        }
        OutlinedButton(onClick = onPrivacyPolicy, modifier = Modifier.fillMaxWidth()) { Text("Privacy Policy & DPDP Rights") }
        OutlinedButton(onClick = onHelpSupport, modifier = Modifier.fillMaxWidth()) { Text("Help & Support") }
        Button(
            onClick = onLogout,
            colors = ButtonDefaults.buttonColors(containerColor = MaterialTheme.colorScheme.error),
            modifier = Modifier.fillMaxWidth(),
        ) { Text("Logout") }
        TextButton(onClick = onBack) { Text("Back") }
    }
}

@Composable
fun PrivacyPolicyScreen(onBack: () -> Unit) {
    Column(modifier = Modifier.fillMaxSize().padding(24.dp).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text("Privacy Policy", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
        Text("Remote Bhi strictly requires explicit user consent before screen sharing, file transfer, or accessibility assistance. No background recording or silent access is ever performed.")
        TextButton(onClick = onBack) { Text("Back") }
    }
}

@Composable
fun HelpSupportScreen(onBack: () -> Unit) {
    Column(modifier = Modifier.fillMaxSize().padding(24.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text("Help & Support", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
        Text("Need assistance? Share your 6-digit temporary code only with a trusted support agent.")
        TextButton(onClick = onBack) { Text("Back") }
    }
}

@Composable
fun AccountDeletionScreen(onDeleted: () -> Unit, onBack: () -> Unit) {
    var confirm by remember { mutableStateOf(false) }
    Column(modifier = Modifier.fillMaxSize().padding(24.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text("Delete Account", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold, color = MaterialTheme.colorScheme.error)
        Text("Under the DPDP Act, deleting your account permanently anonymizes your email, phone number, profile, and revokes all devices.")
        Row(verticalAlignment = Alignment.CenterVertically) {
            Checkbox(checked = confirm, onCheckedChange = { confirm = it })
            Text("I confirm permanent deletion of my account.")
        }
        Button(
            onClick = onDeleted,
            enabled = confirm,
            colors = ButtonDefaults.buttonColors(containerColor = MaterialTheme.colorScheme.error),
            modifier = Modifier.fillMaxWidth(),
        ) { Text("Permanently Delete Account") }
        TextButton(onClick = onBack) { Text("Cancel") }
    }
}
