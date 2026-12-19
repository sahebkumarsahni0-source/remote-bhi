package com.remotebhi.app

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.media.projection.MediaProjectionManager
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import com.remotebhi.app.accessibility.RemoteAssistAccessibilityService
import com.remotebhi.app.capture.ActiveSessionManager
import com.remotebhi.app.capture.ScreenShareService
import com.remotebhi.app.data.api.ApiClient
import com.remotebhi.app.data.api.RespondRequest
import com.remotebhi.app.ui.screens.*
import com.remotebhi.app.ui.theme.RemoteBhiTheme
import kotlinx.coroutines.launch

object Routes {
    const val SPLASH = "splash"
    const val WELCOME = "welcome"
    const val REGISTER = "register"
    const val LOGIN = "login"
    const val OTP_VERIFY = "otp_verify"
    const val HOME = "home"
    const val GENERATE_CODE = "generate_code"
    const val ENTER_CODE = "enter_code"
    const val INCOMING_REQUEST = "incoming_request"
    const val SCREEN_CONSENT = "screen_consent"
    const val LIVE_SHARING = "live_sharing"
    const val FILE_TRANSFER = "file_transfer"
    const val SESSION_HISTORY = "session_history"
    const val SUBSCRIPTION_PLANS = "subscription_plans"
    const val PAYMENT = "payment"
    const val PROFILE = "profile"
    const val SETTINGS = "settings"
    const val PRIVACY_POLICY = "privacy_policy"
    const val HELP_SUPPORT = "help_support"
    const val ACCOUNT_DELETION = "account_deletion"
}

class MainActivity : ComponentActivity() {
    private val openScreenTrigger = mutableStateOf(false)

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        if (intent.getBooleanExtra(ScreenShareService.EXTRA_OPEN_SCREEN, false)) {
            openScreenTrigger.value = true
        }
    }

    @OptIn(ExperimentalMaterial3Api::class)
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (intent?.getBooleanExtra(ScreenShareService.EXTRA_OPEN_SCREEN, false) == true) {
            openScreenTrigger.value = true
        }
        setContent {
            val context = LocalContext.current
            val scope = rememberCoroutineScope()
            var isDarkTheme by remember { mutableStateOf(false) }

            RemoteBhiTheme(darkTheme = isDarkTheme) {
                Surface(modifier = Modifier.fillMaxSize()) {
                    val nav = rememberNavController()
                    val drawerState = rememberDrawerState(DrawerValue.Closed)
                    val savedSession = remember { ApiClient.getAuthSession(context) }

                    var serverUrl by remember { mutableStateOf(ApiClient.getSavedServerUrl(context)) }
                    var accessToken by remember { mutableStateOf(savedSession?.accessToken ?: "") }
                    var deviceId by remember { mutableStateOf(savedSession?.deviceId ?: "") }
                    var userEmail by remember { mutableStateOf(savedSession?.email ?: "") }
                    var isAdminFree by remember { mutableStateOf(savedSession?.isAdminFree ?: false) }
                    var selectedPlan by remember { mutableStateOf("REMOTE_CONTROL") }

                    var pendingSessionId by remember { mutableStateOf("") }
                    var incomingRequester by remember { mutableStateOf("Remote Bhi User") }
                    var isHostSession by remember { mutableStateOf(false) }
                    var mediaProjectionIntent by remember { mutableStateOf<Intent?>(null) }

                    // Show Accessibility disclosure popup on app open if service is OFF
                    var showAccessibilityPopup by remember { mutableStateOf(false) }
                    var checkedAccessibilityOnce by remember { mutableStateOf(false) }

                    val navBackStack by nav.currentBackStackEntryAsState()
                    val currentRoute = navBackStack?.destination?.route
                    val mainTabs = setOf(Routes.HOME, Routes.LIVE_SHARING, Routes.SUBSCRIPTION_PLANS, Routes.SESSION_HISTORY)
                    val showChrome = currentRoute in mainTabs && accessToken.isNotBlank()
                    val isSessionActive by ActiveSessionManager.isActive.collectAsState()

                    // Auto-refresh JWT in background when app opens (never forces logout on network error)
                    LaunchedEffect(Unit) {
                        if (savedSession != null && savedSession.refreshToken.isNotBlank()) {
                            val fresh = ApiClient.tryRefreshAccessToken(context, serverUrl)
                            if (!fresh.isNullOrBlank()) {
                                accessToken = fresh
                            }
                        }
                    }

                    // Jump straight to Screen tab when notification is tapped
                    LaunchedEffect(openScreenTrigger.value, accessToken) {
                        if (openScreenTrigger.value && accessToken.isNotBlank()) {
                            openScreenTrigger.value = false
                            nav.navigate(Routes.LIVE_SHARING) {
                                launchSingleTop = true
                            }
                        }
                    }

                    // Check Accessibility once after entering Home
                    LaunchedEffect(currentRoute) {
                        if (currentRoute == Routes.HOME && !checkedAccessibilityOnce) {
                            checkedAccessibilityOnce = true
                            if (RemoteAssistAccessibilityService.instance == null) {
                                showAccessibilityPopup = true
                            }
                        }
                    }

                    if (showAccessibilityPopup) {
                        AccessibilityDisclosureDialog(
                            onOpenSettings = {
                                showAccessibilityPopup = false
                                runCatching {
                                    context.startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS))
                                }
                            },
                            onDismiss = { showAccessibilityPopup = false },
                        )
                    }

                    ModalNavigationDrawer(
                        drawerState = drawerState,
                        gesturesEnabled = showChrome,
                        drawerContent = {
                            ModalDrawerSheet {
                                Spacer(Modifier.height(16.dp))
                                Text(
                                    "Remote Bhi",
                                    modifier = Modifier.padding(horizontal = 20.dp, vertical = 8.dp),
                                    style = MaterialTheme.typography.headlineSmall,
                                    fontWeight = FontWeight.Bold,
                                    color = MaterialTheme.colorScheme.primary,
                                )
                                if (userEmail.isNotBlank()) {
                                    Text(
                                        userEmail,
                                        modifier = Modifier.padding(horizontal = 20.dp, vertical = 4.dp),
                                        style = MaterialTheme.typography.bodySmall,
                                    )
                                }
                                HorizontalDivider(modifier = Modifier.padding(vertical = 8.dp))
                                NavigationDrawerItem(
                                    label = { Text("Files") },
                                    icon = { Icon(Icons.Default.Folder, contentDescription = null) },
                                    selected = currentRoute == Routes.FILE_TRANSFER,
                                    onClick = {
                                        scope.launch { drawerState.close() }
                                        nav.navigate(Routes.FILE_TRANSFER)
                                    },
                                )
                                NavigationDrawerItem(
                                    label = { Text("Settings") },
                                    icon = { Icon(Icons.Default.Settings, contentDescription = null) },
                                    selected = currentRoute == Routes.SETTINGS,
                                    onClick = {
                                        scope.launch { drawerState.close() }
                                        nav.navigate(Routes.SETTINGS)
                                    },
                                )
                                NavigationDrawerItem(
                                    label = { Text("Profile") },
                                    icon = { Icon(Icons.Default.Person, contentDescription = null) },
                                    selected = currentRoute == Routes.PROFILE,
                                    onClick = {
                                        scope.launch { drawerState.close() }
                                        nav.navigate(Routes.PROFILE)
                                    },
                                )
                                NavigationDrawerItem(
                                    label = { Text("Privacy Policy") },
                                    icon = { Icon(Icons.Default.Policy, contentDescription = null) },
                                    selected = currentRoute == Routes.PRIVACY_POLICY,
                                    onClick = {
                                        scope.launch { drawerState.close() }
                                        nav.navigate(Routes.PRIVACY_POLICY)
                                    },
                                )
                                NavigationDrawerItem(
                                    label = { Text("Help & Support") },
                                    icon = { Icon(Icons.Default.Help, contentDescription = null) },
                                    selected = currentRoute == Routes.HELP_SUPPORT,
                                    onClick = {
                                        scope.launch { drawerState.close() }
                                        nav.navigate(Routes.HELP_SUPPORT)
                                    },
                                )
                                HorizontalDivider(modifier = Modifier.padding(vertical = 8.dp))
                                NavigationDrawerItem(
                                    label = { Text("Logout") },
                                    icon = { Icon(Icons.Default.Logout, contentDescription = null) },
                                    selected = false,
                                    onClick = {
                                        scope.launch { drawerState.close() }
                                        ActiveSessionManager.stopExplicitly(context)
                                        ApiClient.clearAuthSession(context)
                                        accessToken = ""
                                        deviceId = ""
                                        userEmail = ""
                                        isAdminFree = false
                                        checkedAccessibilityOnce = false
                                        nav.navigate(Routes.WELCOME) { popUpTo(0) { inclusive = true } }
                                    },
                                )
                            }
                        },
                    ) {
                        Scaffold(
                            topBar = {
                                if (showChrome && currentRoute != Routes.LIVE_SHARING) {
                                    TopAppBar(
                                        title = {
                                            Text(
                                                when (currentRoute) {
                                                    Routes.HOME -> "Remote Bhi"
                                                    Routes.SUBSCRIPTION_PLANS -> "Plans"
                                                    Routes.SESSION_HISTORY -> "History"
                                                    else -> "Remote Bhi"
                                                },
                                                fontWeight = FontWeight.Bold,
                                            )
                                        },
                                        navigationIcon = {
                                            IconButton(onClick = { scope.launch { drawerState.open() } }) {
                                                Icon(Icons.Default.Menu, contentDescription = "Menu")
                                            }
                                        },
                                    )
                                }
                            },
                            bottomBar = {
                                if (showChrome) {
                                    NavigationBar {
                                        NavigationBarItem(
                                            selected = currentRoute == Routes.HOME,
                                            onClick = {
                                                nav.navigate(Routes.HOME) {
                                                    popUpTo(Routes.HOME) { inclusive = false }
                                                    launchSingleTop = true
                                                }
                                            },
                                            icon = { Icon(Icons.Default.Home, contentDescription = "Home") },
                                            label = { Text("Home") },
                                        )
                                        NavigationBarItem(
                                            selected = currentRoute == Routes.LIVE_SHARING,
                                            onClick = {
                                                nav.navigate(Routes.LIVE_SHARING) {
                                                    launchSingleTop = true
                                                }
                                            },
                                            icon = {
                                                BadgedBox(
                                                    badge = {
                                                        if (isSessionActive) Badge()
                                                    }
                                                ) {
                                                    Icon(Icons.Default.CastConnected, contentDescription = "Screen")
                                                }
                                            },
                                            label = { Text("Screen") },
                                        )
                                        NavigationBarItem(
                                            selected = currentRoute == Routes.SUBSCRIPTION_PLANS,
                                            onClick = {
                                                nav.navigate(Routes.SUBSCRIPTION_PLANS) {
                                                    launchSingleTop = true
                                                }
                                            },
                                            icon = { Icon(Icons.Default.WorkspacePremium, contentDescription = "Plans") },
                                            label = { Text("Plans") },
                                        )
                                        NavigationBarItem(
                                            selected = currentRoute == Routes.SESSION_HISTORY,
                                            onClick = {
                                                nav.navigate(Routes.SESSION_HISTORY) {
                                                    launchSingleTop = true
                                                }
                                            },
                                            icon = { Icon(Icons.Default.History, contentDescription = "History") },
                                            label = { Text("History") },
                                        )
                                    }
                                }
                            },
                        ) { innerPadding ->
                            NavHost(
                                navController = nav,
                                startDestination = Routes.SPLASH,
                                modifier = Modifier.padding(innerPadding),
                            ) {
                                composable(Routes.SPLASH) {
                                    SplashScreen(onFinished = {
                                        val next = if (accessToken.isNotBlank() && deviceId.isNotBlank()) Routes.HOME else Routes.WELCOME
                                        nav.navigate(next) { popUpTo(Routes.SPLASH) { inclusive = true } }
                                    })
                                }
                                composable(Routes.WELCOME) {
                                    WelcomeScreen(
                                        onLoginClick = { nav.navigate(Routes.LOGIN) },
                                        onRegisterClick = { nav.navigate(Routes.REGISTER) },
                                    )
                                }
                                composable(Routes.REGISTER) {
                                    RegisterScreen(
                                        onRegistered = { token, refresh, devId, email, adminFree ->
                                            serverUrl = ApiClient.getSavedServerUrl(context)
                                            accessToken = token
                                            deviceId = devId
                                            userEmail = email
                                            isAdminFree = adminFree
                                            ApiClient.saveAuthSession(context, token, devId, email, adminFree, refresh)
                                            nav.navigate(Routes.HOME) { popUpTo(Routes.WELCOME) { inclusive = true } }
                                        },
                                        onBack = { nav.popBackStack() },
                                    )
                                }
                                composable(Routes.LOGIN) {
                                    LoginScreen(
                                        onLoggedIn = { token, refresh, devId, email, adminFree ->
                                            serverUrl = ApiClient.getSavedServerUrl(context)
                                            accessToken = token
                                            deviceId = devId
                                            userEmail = email
                                            isAdminFree = adminFree
                                            ApiClient.saveAuthSession(context, token, devId, email, adminFree, refresh)
                                            nav.navigate(Routes.HOME) { popUpTo(Routes.WELCOME) { inclusive = true } }
                                        },
                                        onForgotPassword = { nav.navigate(Routes.OTP_VERIFY) },
                                        onBack = { nav.popBackStack() },
                                    )
                                }
                                composable(Routes.OTP_VERIFY) {
                                    OtpVerificationScreen(
                                        onVerified = {
                                            nav.navigate(Routes.HOME) { popUpTo(Routes.WELCOME) { inclusive = true } }
                                        },
                                        onBack = { nav.popBackStack() },
                                    )
                                }
                                composable(Routes.HOME) {
                                    HomeDashboardScreen(
                                        serverUrl = serverUrl,
                                        accessToken = accessToken,
                                        userEmail = userEmail,
                                        isAdminFree = isAdminFree,
                                        onGenerateCodeClick = { nav.navigate(Routes.GENERATE_CODE) },
                                        onEnterCodeClick = { nav.navigate(Routes.ENTER_CODE) },
                                        onOpenActiveScreen = { nav.navigate(Routes.LIVE_SHARING) { launchSingleTop = true } },
                                        onSubscriptionsClick = { nav.navigate(Routes.SUBSCRIPTION_PLANS) { launchSingleTop = true } },
                                    )
                                }
                                composable(Routes.GENERATE_CODE) {
                                    GenerateCodeScreen(
                                        serverUrl = serverUrl,
                                        accessToken = accessToken,
                                        deviceId = deviceId,
                                        onIncomingRequest = { sid, requester ->
                                            pendingSessionId = sid
                                            incomingRequester = requester
                                            nav.navigate(Routes.INCOMING_REQUEST)
                                        },
                                        onBack = { nav.popBackStack() },
                                    )
                                }
                                composable(Routes.ENTER_CODE) {
                                    EnterCodeScreen(
                                        serverUrl = serverUrl,
                                        accessToken = accessToken,
                                        deviceId = deviceId,
                                        onConnected = { sid ->
                                            pendingSessionId = sid
                                            isHostSession = false
                                            mediaProjectionIntent = null
                                            nav.navigate(Routes.LIVE_SHARING) { launchSingleTop = true }
                                        },
                                        onOpenSubscriptions = { nav.navigate(Routes.SUBSCRIPTION_PLANS) },
                                        onBack = { nav.popBackStack() },
                                    )
                                }
                                composable(Routes.INCOMING_REQUEST) {
                                    IncomingRequestScreen(
                                        requesterName = incomingRequester,
                                        onAccept = { nav.navigate(Routes.SCREEN_CONSENT) },
                                        onReject = {
                                            scope.launch {
                                                runCatching {
                                                    ApiClient.create(serverUrl).respondToSession(
                                                        "Bearer $accessToken",
                                                        pendingSessionId,
                                                        RespondRequest("REJECT", false),
                                                    )
                                                }
                                                nav.popBackStack()
                                            }
                                        },
                                    )
                                }
                                composable(Routes.SCREEN_CONSENT) {
                                    var submitting by remember { mutableStateOf(false) }
                                    var consentErr by remember { mutableStateOf<String?>(null) }

                                    val mediaProjectionLauncher = rememberLauncherForActivityResult(
                                        ActivityResultContracts.StartActivityForResult()
                                    ) { result ->
                                        if (result.resultCode == Activity.RESULT_OK && result.data != null) {
                                            val serviceIntent = Intent(context, ScreenShareService::class.java)
                                            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                                                context.startForegroundService(serviceIntent)
                                            } else {
                                                context.startService(serviceIntent)
                                            }
                                            scope.launch {
                                                submitting = true
                                                runCatching {
                                                    val resp = ApiClient.create(serverUrl).respondToSession(
                                                        "Bearer $accessToken",
                                                        pendingSessionId,
                                                        RespondRequest("ACCEPT", true),
                                                    )
                                                    if (!resp.isSuccessful) {
                                                        error("Failed to accept session (${resp.code()})")
                                                    }
                                                    mediaProjectionIntent = result.data
                                                    isHostSession = true
                                                    nav.navigate(Routes.LIVE_SHARING) { launchSingleTop = true }
                                                }.onFailure { err ->
                                                    consentErr = err.message
                                                    context.stopService(Intent(context, ScreenShareService::class.java))
                                                }
                                                submitting = false
                                            }
                                        } else {
                                            consentErr = "Screen capture permission was denied."
                                        }
                                    }

                                    ScreenShareConsentDialog(
                                        requesterLabel = incomingRequester,
                                        isSubmitting = submitting,
                                        errorMessage = consentErr,
                                        onAcceptWithConsent = {
                                            val mpm = context.getSystemService(Context.MEDIA_PROJECTION_SERVICE) as MediaProjectionManager
                                            mediaProjectionLauncher.launch(mpm.createScreenCaptureIntent())
                                        },
                                        onReject = {
                                            scope.launch {
                                                runCatching {
                                                    ApiClient.create(serverUrl).respondToSession(
                                                        "Bearer $accessToken",
                                                        pendingSessionId,
                                                        RespondRequest("REJECT", false),
                                                    )
                                                }
                                                nav.popBackStack(Routes.HOME, inclusive = false)
                                            }
                                        },
                                    )
                                }
                                composable(Routes.LIVE_SHARING) {
                                    LiveScreenSharingScreen(
                                        serverUrl = serverUrl,
                                        accessToken = accessToken,
                                        sessionId = if (isSessionActive) ActiveSessionManager.sessionId.value else pendingSessionId,
                                        isHost = isHostSession,
                                        mediaProjectionIntent = mediaProjectionIntent,
                                        onOpenFileTransfer = { nav.navigate(Routes.FILE_TRANSFER) },
                                        onOpenSubscriptions = { nav.navigate(Routes.SUBSCRIPTION_PLANS) },
                                        onEnterCode = { nav.navigate(Routes.ENTER_CODE) },
                                        onGenerateCode = { nav.navigate(Routes.GENERATE_CODE) },
                                        onMinimizeToApp = {
                                            nav.navigate(Routes.HOME) {
                                                popUpTo(Routes.HOME) { inclusive = false }
                                                launchSingleTop = true
                                            }
                                        },
                                        onStopSharing = {
                                            pendingSessionId = ""
                                            mediaProjectionIntent = null
                                            nav.navigate(Routes.HOME) {
                                                popUpTo(Routes.HOME) { inclusive = false }
                                                launchSingleTop = true
                                            }
                                        },
                                    )
                                }
                                composable(Routes.FILE_TRANSFER) {
                                    FileTransferScreen(onBack = { nav.popBackStack() })
                                }
                                composable(Routes.SESSION_HISTORY) {
                                    SessionHistoryScreen(
                                        serverUrl = serverUrl,
                                        accessToken = accessToken,
                                        onBack = { nav.popBackStack() },
                                    )
                                }
                                composable(Routes.SUBSCRIPTION_PLANS) {
                                    SubscriptionPlansScreen(
                                        serverUrl = serverUrl,
                                        accessToken = accessToken,
                                        onSelectPlan = { tier ->
                                            selectedPlan = tier
                                            nav.navigate(Routes.PAYMENT)
                                        },
                                        onBack = { nav.popBackStack() },
                                    )
                                }
                                composable(Routes.PAYMENT) {
                                    PaymentScreen(
                                        serverUrl = serverUrl,
                                        accessToken = accessToken,
                                        planTier = selectedPlan,
                                        onPaymentSuccess = { nav.popBackStack(Routes.HOME, inclusive = false) },
                                        onBack = { nav.popBackStack() },
                                    )
                                }
                                composable(Routes.PROFILE) {
                                    UserProfileScreen(
                                        onAccountDeletion = { nav.navigate(Routes.ACCOUNT_DELETION) },
                                        onBack = { nav.popBackStack() },
                                    )
                                }
                                composable(Routes.SETTINGS) {
                                    SettingsScreen(
                                        isDarkTheme = isDarkTheme,
                                        onToggleDarkTheme = { isDarkTheme = it },
                                        onServerUrlUpdated = { serverUrl = it },
                                        onPrivacyPolicy = { nav.navigate(Routes.PRIVACY_POLICY) },
                                        onHelpSupport = { nav.navigate(Routes.HELP_SUPPORT) },
                                        onLogout = {
                                            ActiveSessionManager.stopExplicitly(context)
                                            ApiClient.clearAuthSession(context)
                                            accessToken = ""
                                            deviceId = ""
                                            userEmail = ""
                                            isAdminFree = false
                                            checkedAccessibilityOnce = false
                                            nav.navigate(Routes.WELCOME) { popUpTo(0) { inclusive = true } }
                                        },
                                        onBack = { nav.popBackStack() },
                                    )
                                }
                                composable(Routes.PRIVACY_POLICY) {
                                    PrivacyPolicyScreen(onBack = { nav.popBackStack() })
                                }
                                composable(Routes.HELP_SUPPORT) {
                                    HelpSupportScreen(onBack = { nav.popBackStack() })
                                }
                                composable(Routes.ACCOUNT_DELETION) {
                                    AccountDeletionScreen(
                                        onDeleted = {
                                            ActiveSessionManager.stopExplicitly(context)
                                            ApiClient.clearAuthSession(context)
                                            accessToken = ""
                                            deviceId = ""
                                            nav.navigate(Routes.WELCOME) { popUpTo(0) { inclusive = true } }
                                        },
                                        onBack = { nav.popBackStack() },
                                    )
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
