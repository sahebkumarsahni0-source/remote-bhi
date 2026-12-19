package com.remotebhi.app.capture

import android.content.Context
import android.content.Intent
import com.remotebhi.app.data.api.ApiClient
import com.remotebhi.app.data.api.DisconnectRequest
import com.remotebhi.app.webrtc.VideoQuality
import com.remotebhi.app.webrtc.WebRtcSessionManager
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import org.webrtc.PeerConnection
import org.webrtc.VideoTrack

/**
 * Process-level holder for the active Remote Bhi WebRTC session.
 * Keeps Host screen sharing and Helper viewing alive even when the user
 * switches tabs inside the app or swipes the app away from Recents.
 * Session stops ONLY when the user explicitly clicks "Stop".
 */
object ActiveSessionManager {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)

    private var rtcManager: WebRtcSessionManager? = null
    private var activeServerUrl: String = ""
    private var activeAccessToken: String = ""

    private val _isActive = MutableStateFlow(false)
    val isActive: StateFlow<Boolean> = _isActive.asStateFlow()

    private val _sessionId = MutableStateFlow("")
    val sessionId: StateFlow<String> = _sessionId.asStateFlow()

    private val _isHost = MutableStateFlow(false)
    val isHost: StateFlow<Boolean> = _isHost.asStateFlow()

    private val _isPaused = MutableStateFlow(false)
    val isPaused: StateFlow<Boolean> = _isPaused.asStateFlow()

    private val _statusText = MutableStateFlow("No active session")
    val statusText: StateFlow<String> = _statusText.asStateFlow()

    private val _remoteTrack = MutableStateFlow<VideoTrack?>(null)
    val remoteTrack: StateFlow<VideoTrack?> = _remoteTrack.asStateFlow()

    private val _videoQuality = MutableStateFlow(VideoQuality.FHD_1080)
    val videoQuality: StateFlow<VideoQuality> = _videoQuality.asStateFlow()

    fun getEglBase() = rtcManager?.eglBase

    fun getManager() = rtcManager

    fun setVideoQuality(quality: VideoQuality) {
        _videoQuality.value = quality
        rtcManager?.updateBitrateForQuality(quality)
    }

    fun startSession(
        context: Context,
        serverUrl: String,
        accessToken: String,
        sessionId: String,
        isHost: Boolean,
        mediaProjectionIntent: Intent? = null,
        quality: VideoQuality = _videoQuality.value,
    ) {
        if (_isActive.value && _sessionId.value == sessionId && rtcManager != null) {
            return
        }
        stopSessionInternal(context, notifyServer = false)

        activeServerUrl = serverUrl
        activeAccessToken = accessToken
        _sessionId.value = sessionId
        _isHost.value = isHost
        _isPaused.value = false
        _isActive.value = true
        _videoQuality.value = quality
        _remoteTrack.value = null
        _statusText.value = if (isHost) "Starting live share..." else "Connecting to host..."

        val appCtx = context.applicationContext
        val manager = WebRtcSessionManager(
            context = appCtx,
            wsBaseUrl = ApiClient.toWsBaseUrl(serverUrl),
            sessionId = sessionId,
            accessToken = accessToken,
            isHost = isHost,
            onStatusChange = { msg -> _statusText.value = msg },
            onRemoteVideoTrack = { track -> _remoteTrack.value = track },
            onSessionStopped = { stopSessionInternal(appCtx, notifyServer = false) },
        )
        rtcManager = manager

        scope.launch {
            val iceList = runCatching {
                val resp = ApiClient.create(serverUrl).getIceServers("Bearer $accessToken")
                resp.body()?.ice_servers?.mapNotNull { item ->
                    val urlsObj = item["urls"]
                    val urls = when (urlsObj) {
                        is String -> listOf(urlsObj)
                        is List<*> -> urlsObj.filterIsInstance<String>()
                        else -> emptyList()
                    }
                    if (urls.isEmpty()) null
                    else {
                        val builder = PeerConnection.IceServer.builder(urls)
                        (item["username"] as? String)?.let { builder.setUsername(it) }
                        (item["credential"] as? String)?.let { builder.setPassword(it) }
                        builder.createIceServer()
                    }
                }
            }.getOrNull()

            if (rtcManager === manager) {
                manager.start(
                    mediaProjectionIntent = mediaProjectionIntent,
                    iceServersInput = iceList,
                    quality = quality,
                )
            }
        }
    }

    fun togglePause() {
        val next = !_isPaused.value
        _isPaused.value = next
        rtcManager?.setPaused(next)
    }

    fun stopExplicitly(context: Context) {
        stopSessionInternal(context.applicationContext, notifyServer = true)
    }

    private fun stopSessionInternal(context: Context, notifyServer: Boolean) {
        val sid = _sessionId.value
        val sUrl = activeServerUrl
        val token = activeAccessToken

        if (notifyServer && sid.isNotBlank() && sUrl.isNotBlank() && token.isNotBlank()) {
            scope.launch(Dispatchers.IO) {
                runCatching {
                    ApiClient.create(sUrl).disconnectSession(
                        "Bearer $token",
                        sid,
                        DisconnectRequest("Stopped by user"),
                    )
                }
            }
        }

        runCatching { rtcManager?.stop() }
        rtcManager = null
        _isActive.value = false
        _sessionId.value = ""
        _isPaused.value = false
        _remoteTrack.value = null
        _statusText.value = "Session stopped"

        runCatching {
            context.stopService(Intent(context, ScreenShareService::class.java))
        }
    }
}
