package com.remotebhi.app.ui.screens

import android.content.Intent
import android.provider.Settings
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ArrowBack
import androidx.compose.material.icons.filled.CastConnected
import androidx.compose.material.icons.filled.QrCode2
import androidx.compose.material.icons.filled.VerifiedUser
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.IntSize
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.remotebhi.app.accessibility.RemoteAssistAccessibilityService
import com.remotebhi.app.capture.ActiveSessionManager
import com.remotebhi.app.data.api.ApiClient
import com.remotebhi.app.webrtc.VideoQuality
import com.remotebhi.app.webrtc.attachRemoteTrack
import org.webrtc.SurfaceViewRenderer
import kotlin.math.hypot

@Composable
fun AccessibilityDisclosureDialog(
    onOpenSettings: () -> Unit,
    onDismiss: () -> Unit,
) {
    AlertDialog(
        onDismissRequest = onDismiss,
        icon = { Icon(Icons.Default.VerifiedUser, contentDescription = null) },
        title = { Text("Enable Remote Control Permission") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(
                    "Remote Bhi uses the Android AccessibilityService API only to perform tap and swipe gestures " +
                        "during an active remote support session that YOU explicitly accept.",
                    style = MaterialTheme.typography.bodyMedium,
                )
                Text(
                    "We never collect passwords, personal data, or control your phone without your live consent. " +
                        "Tap Allow below to turn on Remote Bhi in Accessibility settings.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        },
        confirmButton = {
            Button(onClick = onOpenSettings) {
                Text("Allow in Settings")
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) {
                Text("Not Now")
            }
        },
    )
}

@Composable
fun HomeDashboardScreen(
    serverUrl: String = "",
    accessToken: String = "",
    userEmail: String = "",
    isAdminFree: Boolean = false,
    onGenerateCodeClick: () -> Unit,
    onEnterCodeClick: () -> Unit,
    onOpenActiveScreen: () -> Unit = {},
    onSubscriptionsClick: () -> Unit = {},
) {
    val context = LocalContext.current
    val isSessionActive by ActiveSessionManager.isActive.collectAsState()
    val isHostActive by ActiveSessionManager.isHost.collectAsState()
    val selectedQuality by ActiveSessionManager.videoQuality.collectAsState()
    var planBadge by remember { mutableStateOf(if (isAdminFree) "Admin — All Features Free" else "Checking plan...") }

    LaunchedEffect(serverUrl, accessToken) {
        if (serverUrl.isNotBlank() && accessToken.isNotBlank()) {
            runCatching {
                val resp = ApiClient.create(serverUrl).getCurrentSubscription("Bearer $accessToken")
                val s = resp.body()
                if (s != null) {
                    planBadge = when {
                        s.is_admin_free_tier -> "Admin — Unlimited Free Access"
                        s.active -> "${s.status_label ?: "Active Plan"}${if (s.has_remote_control) " • Remote Control" else ""}"
                        s.free_trial_remaining > 0 -> "Free Trial: 1 Session Remaining"
                        else -> "Trial Ended — Upgrade to Continue"
                    }
                }
            }
        }
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(20.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        if (userEmail.isNotBlank()) {
            Text(
                text = userEmail,
                style = MaterialTheme.typography.titleSmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
        Surface(
            color = MaterialTheme.colorScheme.primaryContainer,
            shape = MaterialTheme.shapes.small,
            onClick = onSubscriptionsClick,
        ) {
            Text(
                text = planBadge,
                modifier = Modifier.padding(horizontal = 12.dp, vertical = 6.dp),
                style = MaterialTheme.typography.labelLarge,
                color = MaterialTheme.colorScheme.onPrimaryContainer,
                fontWeight = FontWeight.SemiBold,
            )
        }

        if (isSessionActive) {
            Card(
                colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.secondaryContainer),
                modifier = Modifier.fillMaxWidth(),
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth().padding(16.dp),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text(
                            if (isHostActive) "Sharing Your Screen (Live)" else "Remote Session Active",
                            fontWeight = FontWeight.Bold,
                        )
                        Text("Tap to open live screen anytime", style = MaterialTheme.typography.bodySmall)
                    }
                    Button(onClick = onOpenActiveScreen) {
                        Text("Open Screen")
                    }
                }
            }
        }

        Card(modifier = Modifier.fillMaxWidth()) {
            Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Icon(Icons.Default.QrCode2, contentDescription = null, tint = MaterialTheme.colorScheme.primary)
                    Text("Need Help? Share Your Screen", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
                }
                Text(
                    "Generate a 6-digit code. Even if you close the app after giving consent, sharing stays active until you tap Stop.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                Button(onClick = onGenerateCodeClick, modifier = Modifier.fillMaxWidth()) {
                    Text("Generate 6-Digit Code")
                }
            }
        }

        Card(modifier = Modifier.fillMaxWidth()) {
            Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Icon(Icons.Default.CastConnected, contentDescription = null, tint = MaterialTheme.colorScheme.primary)
                    Text("Help Someone Else (View / Control)", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
                }
                Text(
                    "Enter partner's code to view in HD / Full HD 1080p+ and control their screen.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                OutlinedButton(onClick = onEnterCodeClick, modifier = Modifier.fillMaxWidth()) {
                    Text("Enter Connection Code")
                }
            }
        }

        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text("Stream Quality", style = MaterialTheme.typography.labelLarge, fontWeight = FontWeight.SemiBold)
            Row(
                modifier = Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                VideoQuality.entries.forEach { q ->
                    FilterChip(
                        selected = selectedQuality == q,
                        onClick = {
                            ActiveSessionManager.setVideoQuality(q)
                            ApiClient.saveVideoQuality(context, q.name)
                        },
                        label = { Text(q.label) },
                    )
                }
            }
        }
    }
}

@Composable
fun ScreenShareConsentDialog(
    requesterLabel: String,
    isSubmitting: Boolean = false,
    errorMessage: String? = null,
    onAcceptWithConsent: () -> Unit,
    onReject: () -> Unit,
) {
    AlertDialog(
        onDismissRequest = onReject,
        title = { Text("Screen Sharing Consent") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(
                    "$requesterLabel wants to view your screen for technical support. " +
                        "Sharing stays active even if you switch apps, and you can stop anytime using the Stop button or notification."
                )
                if (!errorMessage.isNullOrBlank()) {
                    Text(errorMessage, color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall)
                }
            }
        },
        confirmButton = {
            Button(onClick = onAcceptWithConsent, enabled = !isSubmitting) {
                Text(if (isSubmitting) "Starting..." else "Accept & Share Screen")
            }
        },
        dismissButton = { OutlinedButton(onClick = onReject, enabled = !isSubmitting) { Text("Reject") } },
    )
}

@Composable
fun LiveScreenSharingScreen(
    serverUrl: String,
    accessToken: String,
    sessionId: String,
    isHost: Boolean,
    mediaProjectionIntent: Intent?,
    onOpenFileTransfer: () -> Unit = {},
    onOpenSubscriptions: () -> Unit = {},
    onEnterCode: () -> Unit = {},
    onGenerateCode: () -> Unit = {},
    onMinimizeToApp: () -> Unit = {},
    onStopSharing: () -> Unit,
) {
    val context = LocalContext.current
    val isActive by ActiveSessionManager.isActive.collectAsState()
    val statusText by ActiveSessionManager.statusText.collectAsState()
    val isPaused by ActiveSessionManager.isPaused.collectAsState()
    val remoteVideoTrack by ActiveSessionManager.remoteTrack.collectAsState()
    val selectedQuality by ActiveSessionManager.videoQuality.collectAsState()

    var remoteControlEnabled by remember { mutableStateOf(false) }
    var hasRemoteControlAccess by remember { mutableStateOf(true) }
    var controlWarning by remember { mutableStateOf<String?>(null) }
    var assistConsent by remember { mutableStateOf(RemoteAssistAccessibilityService.sessionConsentGranted) }
    var videoSize by remember { mutableStateOf(IntSize(1, 1)) }

    // Start session if one was passed and isn't already running
    LaunchedEffect(sessionId, isHost, mediaProjectionIntent) {
        if (sessionId.isNotBlank() && (!isActive || ActiveSessionManager.sessionId.value != sessionId)) {
            val savedQ = runCatching {
                VideoQuality.valueOf(ApiClient.getSavedVideoQuality(context))
            }.getOrDefault(VideoQuality.FHD_1080)
            ActiveSessionManager.startSession(
                context = context,
                serverUrl = serverUrl,
                accessToken = accessToken,
                sessionId = sessionId,
                isHost = isHost,
                mediaProjectionIntent = mediaProjectionIntent,
                quality = savedQ,
            )
        }
        if (!isHost && serverUrl.isNotBlank() && accessToken.isNotBlank()) {
            runCatching {
                val sub = ApiClient.create(serverUrl).getCurrentSubscription("Bearer $accessToken").body()
                if (sub != null) {
                    hasRemoteControlAccess = sub.has_remote_control
                }
            }
        }
    }

    // Empty state when user taps "Screen" tab with no active session
    if (!isActive && sessionId.isBlank()) {
        Column(
            modifier = Modifier.fillMaxSize().padding(24.dp),
            verticalArrangement = Arrangement.Center,
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Icon(
                Icons.Default.CastConnected,
                contentDescription = null,
                modifier = Modifier.size(64.dp),
                tint = MaterialTheme.colorScheme.primary,
            )
            Spacer(Modifier.height(12.dp))
            Text("No Active Screen Session", style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold)
            Spacer(Modifier.height(6.dp))
            Text(
                "Connect to someone's phone or share your screen to view it here anytime.",
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            Spacer(Modifier.height(20.dp))
            Button(onClick = onEnterCode, modifier = Modifier.fillMaxWidth()) {
                Text("Enter Code (View Remote Screen)")
            }
            Spacer(Modifier.height(10.dp))
            OutlinedButton(onClick = onGenerateCode, modifier = Modifier.fillMaxWidth()) {
                Text("Generate Code (Share My Screen)")
            }
        }
        return
    }

    val effectiveIsHost = ActiveSessionManager.isHost.collectAsState().value
    val rtcManager = ActiveSessionManager.getManager()

    Column(
        modifier = Modifier
            .fillMaxSize()
            .padding(8.dp),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth().padding(bottom = 6.dp),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            IconButton(onClick = onMinimizeToApp) {
                Icon(Icons.Default.ArrowBack, contentDescription = "Back to app (keep active)")
            }
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = if (isPaused) "Screen Sharing Paused" else if (effectiveIsHost) "Sharing Your Screen" else "Live Remote Screen",
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.Bold,
                )
                Text(
                    text = "${controlWarning ?: statusText} • ${selectedQuality.label}",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.primary,
                )
            }
            Button(
                onClick = {
                    ActiveSessionManager.stopExplicitly(context)
                    onStopSharing()
                },
                colors = ButtonDefaults.buttonColors(containerColor = MaterialTheme.colorScheme.error),
            ) { Text("Stop") }
        }

        if (!effectiveIsHost) {
            Row(
                modifier = Modifier.fillMaxWidth().padding(horizontal = 4.dp, vertical = 2.dp),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text("Remote Touch Control (Tap/Swipe)", style = MaterialTheme.typography.bodyMedium)
                Switch(
                    checked = remoteControlEnabled,
                    onCheckedChange = { wantEnable ->
                        if (wantEnable && !hasRemoteControlAccess) {
                            controlWarning = "Remote Control Pro (₹999/mo) required after 1st free trial."
                            remoteControlEnabled = false
                        } else {
                            controlWarning = null
                            remoteControlEnabled = wantEnable
                        }
                    },
                )
            }
            if (!hasRemoteControlAccess) {
                OutlinedButton(
                    onClick = onOpenSubscriptions,
                    modifier = Modifier.fillMaxWidth().padding(bottom = 6.dp),
                ) { Text("Upgrade to Remote Control Pro (₹999/mo)") }
            }

            Box(
                modifier = Modifier
                    .weight(1f)
                    .fillMaxWidth()
                    .background(Color.Black)
                    .onSizeChanged { videoSize = it },
                contentAlignment = Alignment.Center,
            ) {
                val track = remoteVideoTrack
                val eglBase = ActiveSessionManager.getEglBase()
                if (track != null && eglBase != null) {
                    AndroidView(
                        modifier = Modifier.fillMaxSize(),
                        factory = { ctx ->
                            SurfaceViewRenderer(ctx).apply {
                                attachRemoteTrack(eglBase, track)
                            }
                        },
                        onRelease = { renderer ->
                            runCatching { track.removeSink(renderer) }
                            runCatching { renderer.release() }
                        },
                    )
                    if (remoteControlEnabled) {
                        Box(
                            modifier = Modifier
                                .fillMaxSize()
                                .pointerInput(videoSize) {
                                    awaitEachGesture {
                                        val down = awaitFirstDown(requireUnconsumed = false)
                                        val start = down.position
                                        var last = start
                                        while (true) {
                                            val event = awaitPointerEvent()
                                            val change = event.changes.firstOrNull { it.id == down.id } ?: break
                                            last = change.position
                                            change.consume()
                                            if (!change.pressed) break
                                        }
                                        val w = videoSize.width.coerceAtLeast(1).toFloat()
                                        val h = videoSize.height.coerceAtLeast(1).toFloat()
                                        val dist = hypot((last.x - start.x).toDouble(), (last.y - start.y).toDouble())
                                        if (dist < 18.0) {
                                            rtcManager?.sendRemoteTap(
                                                (start.x / w).coerceIn(0f, 1f),
                                                (start.y / h).coerceIn(0f, 1f),
                                            )
                                        } else {
                                            rtcManager?.sendRemoteSwipe(
                                                (start.x / w).coerceIn(0f, 1f),
                                                (start.y / h).coerceIn(0f, 1f),
                                                (last.x / w).coerceIn(0f, 1f),
                                                (last.y / h).coerceIn(0f, 1f),
                                            )
                                        }
                                    }
                                },
                        )
                    }
                } else {
                    Text("Waiting for live video stream...", color = Color.White)
                }
            }
        } else {
            Card(modifier = Modifier.fillMaxWidth().padding(vertical = 8.dp)) {
                Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text("Host Controls", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
                    Text(
                        "You can close or minimize this app — sharing stays active until you tap Stop.",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text("Allow Remote Tap/Swipe Control")
                        Switch(
                            checked = assistConsent,
                            onCheckedChange = { enabled ->
                                assistConsent = enabled
                                RemoteAssistAccessibilityService.sessionConsentGranted = enabled
                            },
                        )
                    }
                    var accessibilityReady by remember { mutableStateOf(RemoteAssistAccessibilityService.instance != null) }
                    val lifecycleOwner = LocalLifecycleOwner.current
                    DisposableEffect(lifecycleOwner) {
                        val obs = LifecycleEventObserver { _, event ->
                            if (event == Lifecycle.Event.ON_RESUME) {
                                accessibilityReady = RemoteAssistAccessibilityService.instance != null
                            }
                        }
                        lifecycleOwner.lifecycle.addObserver(obs)
                        onDispose { lifecycleOwner.lifecycle.removeObserver(obs) }
                    }
                    if (assistConsent && !accessibilityReady) {
                        Text(
                            "Touch control ke liye Settings -> Accessibility -> Remote Bhi ON karein.",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.error,
                        )
                        OutlinedButton(
                            onClick = { context.startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)) },
                            modifier = Modifier.fillMaxWidth(),
                        ) { Text("Open Accessibility Settings") }
                    } else if (assistConsent && accessibilityReady) {
                        Text(
                            "Remote Touch Control Active",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.primary,
                        )
                    }
                    Row(
                        modifier = Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        VideoQuality.entries.forEach { q ->
                            FilterChip(
                                selected = selectedQuality == q,
                                onClick = {
                                    ActiveSessionManager.setVideoQuality(q)
                                    ApiClient.saveVideoQuality(context, q.name)
                                },
                                label = { Text(q.label) },
                            )
                        }
                    }
                    Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        OutlinedButton(onClick = { ActiveSessionManager.togglePause() }, modifier = Modifier.weight(1f)) {
                            Text(if (isPaused) "Resume" else "Pause")
                        }
                        OutlinedButton(onClick = onOpenFileTransfer, modifier = Modifier.weight(1f)) {
                            Text("Send File")
                        }
                    }
                }
            }
        }
    }
}
