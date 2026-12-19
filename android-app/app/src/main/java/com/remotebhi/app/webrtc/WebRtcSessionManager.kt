package com.remotebhi.app.webrtc

import android.content.Context
import android.content.Intent
import android.media.projection.MediaProjection
import android.os.Handler
import android.os.Looper
import android.util.DisplayMetrics
import android.view.WindowManager
import com.remotebhi.app.accessibility.RemoteAssistAccessibilityService
import org.json.JSONObject
import org.webrtc.DataChannel
import org.webrtc.DefaultVideoDecoderFactory
import org.webrtc.DefaultVideoEncoderFactory
import org.webrtc.EglBase
import org.webrtc.IceCandidate
import org.webrtc.MediaConstraints
import org.webrtc.MediaStream
import org.webrtc.PeerConnection
import org.webrtc.PeerConnectionFactory
import org.webrtc.RendererCommon
import org.webrtc.RtpParameters
import org.webrtc.RtpReceiver
import org.webrtc.ScreenCapturerAndroid
import org.webrtc.SdpObserver
import org.webrtc.SessionDescription
import org.webrtc.SurfaceTextureHelper
import org.webrtc.SurfaceViewRenderer
import org.webrtc.VideoCapturer
import org.webrtc.VideoSource
import org.webrtc.VideoTrack
import java.nio.ByteBuffer


enum class VideoQuality(val label: String, val targetWidth: Int, val maxBitrateBps: Int, val minBitrateBps: Int, val fps: Int) {
    AUTO("Auto (HD+)", 1080, 3_500_000, 600_000, 30),
    HD_720("HD 720p", 720, 2_200_000, 400_000, 30),
    FHD_1080("Full HD 1080p", 1080, 4_500_000, 900_000, 30),
    QHD_1440("Ultra 1440p+", 1440, 6_500_000, 1_200_000, 30),
}

class WebRtcSessionManager(
    private val context: Context,
    private val wsBaseUrl: String,
    private val sessionId: String,
    private val accessToken: String,
    private val isHost: Boolean,
    private val onStatusChange: (String) -> Unit,
    private val onRemoteVideoTrack: (VideoTrack?) -> Unit,
    private val onSessionStopped: () -> Unit,
) {
    private val mainHandler = Handler(Looper.getMainLooper())
    val eglBase: EglBase = EglBase.create()
    private var factory: PeerConnectionFactory? = null
    private var peerConnection: PeerConnection? = null
    private var signalingClient: SignalingClient? = null
    private var controlChannel: DataChannel? = null
    private var videoCapturer: VideoCapturer? = null
    private var videoSource: VideoSource? = null
    private var localVideoTrack: VideoTrack? = null
    private var videoSender: org.webrtc.RtpSender? = null
    private var activeQuality: VideoQuality = VideoQuality.FHD_1080
    private var surfaceTextureHelper: SurfaceTextureHelper? = null
    private var isPaused = false

    private val iceLock = Any()
    private var remoteDescriptionSet = false
    private val pendingRemoteIce = mutableListOf<IceCandidate>()
    private var isSocketOpen = false
    private var offerSent = false

    fun start(mediaProjectionIntent: Intent? = null, iceServersInput: List<PeerConnection.IceServer>? = null, quality: VideoQuality = VideoQuality.FHD_1080) {
        activeQuality = quality
        mainHandler.post { onStatusChange(if (isHost) "Starting screen capture..." else "Connecting to host...") }
        PeerConnectionFactory.initialize(
            PeerConnectionFactory.InitializationOptions.builder(context.applicationContext)
                .createInitializationOptions()
        )
        factory = PeerConnectionFactory.builder()
            .setVideoEncoderFactory(DefaultVideoEncoderFactory(eglBase.eglBaseContext, true, true))
            .setVideoDecoderFactory(DefaultVideoDecoderFactory(eglBase.eglBaseContext))
            .createPeerConnectionFactory()

        val iceServers = iceServersInput?.takeIf { it.isNotEmpty() } ?: listOf(
            PeerConnection.IceServer.builder("stun:stun.l.google.com:19302").createIceServer(),
            PeerConnection.IceServer.builder("stun:stun1.l.google.com:19302").createIceServer(),
        )
        val rtcConfig = PeerConnection.RTCConfiguration(iceServers).apply {
            sdpSemantics = PeerConnection.SdpSemantics.UNIFIED_PLAN
            continualGatheringPolicy = PeerConnection.ContinualGatheringPolicy.GATHER_CONTINUALLY
        }

        peerConnection = factory?.createPeerConnection(rtcConfig, object : PeerConnection.Observer {
            override fun onSignalingChange(state: PeerConnection.SignalingState?) {}
            override fun onIceConnectionChange(state: PeerConnection.IceConnectionState?) {
                when (state) {
                    PeerConnection.IceConnectionState.CONNECTED -> mainHandler.post { onStatusChange("Live Connected") }
                    PeerConnection.IceConnectionState.DISCONNECTED,
                    PeerConnection.IceConnectionState.FAILED -> mainHandler.post { onStatusChange("Connection interrupted") }
                    else -> {}
                }
            }
            override fun onIceConnectionReceivingChange(receiving: Boolean) {}
            override fun onIceGatheringChange(state: PeerConnection.IceGatheringState?) {}
            override fun onIceCandidate(candidate: IceCandidate?) {
                candidate ?: return
                val candJson = JSONObject().apply {
                    put("sdpMid", candidate.sdpMid)
                    put("sdpMLineIndex", candidate.sdpMLineIndex)
                    put("candidate", candidate.sdp)
                }
                signalingClient?.sendSignal("ice_candidate", mapOf("candidate" to candJson))
            }
            override fun onIceCandidatesRemoved(candidates: Array<out IceCandidate>?) {}
            override fun onAddStream(stream: MediaStream?) {
                val track = stream?.videoTracks?.firstOrNull()
                if (track != null) {
                    track.setEnabled(true)
                    mainHandler.post { onRemoteVideoTrack(track) }
                }
            }
            override fun onRemoveStream(stream: MediaStream?) {}
            override fun onDataChannel(channel: DataChannel?) {
                channel ?: return
                registerControlChannel(channel)
            }
            override fun onRenegotiationNeeded() {}
            override fun onAddTrack(receiver: RtpReceiver?, streams: Array<out MediaStream>?) {
                val track = receiver?.track() as? VideoTrack
                if (track != null) {
                    track.setEnabled(true)
                    mainHandler.post { onRemoteVideoTrack(track) }
                }
            }
        })

        if (isHost) {
            val dcInit = DataChannel.Init().apply { ordered = true }
            peerConnection?.createDataChannel("control", dcInit)?.let { registerControlChannel(it) }
            if (mediaProjectionIntent != null) {
                startScreenCapture(mediaProjectionIntent)
            }
        }

        signalingClient = SignalingClient(
            wsBaseUrl = wsBaseUrl,
            sessionId = sessionId,
            accessToken = accessToken,
            onSignalReceived = ::handleSignal,
            onClosed = { reason ->
                isSocketOpen = false
                mainHandler.post { onStatusChange("Disconnected: $reason") }
            },
            onOpen = {
                isSocketOpen = true
                if (isHost) {
                    ensureOfferSent()
                } else {
                    signalingClient?.sendSignal("viewer_ready")
                }
            },
        )
        signalingClient?.connect()
    }

    private fun registerControlChannel(channel: DataChannel) {
        controlChannel = channel
        channel.registerObserver(object : DataChannel.Observer {
            override fun onBufferedAmountChange(previousAmount: Long) {}
            override fun onStateChange() {}
            override fun onMessage(buffer: DataChannel.Buffer?) {
                buffer ?: return
                val bytes = ByteArray(buffer.data.remaining())
                buffer.data.get(bytes)
                runCatching { JSONObject(String(bytes, Charsets.UTF_8)) }.onSuccess(::handleSignal)
            }
        })
    }

    private fun startScreenCapture(permissionIntent: Intent) {
        val wm = context.getSystemService(Context.WINDOW_SERVICE) as WindowManager
        val metrics = DisplayMetrics()
        @Suppress("DEPRECATION")
        wm.defaultDisplay.getRealMetrics(metrics)
        val srcW = metrics.widthPixels.coerceAtLeast(1)
        val srcH = metrics.heightPixels.coerceAtLeast(1)
        val desiredW = activeQuality.targetWidth
        val targetW = if (srcW >= desiredW) desiredW else (srcW / 2) * 2
        val scale = targetW.toFloat() / srcW.toFloat()
        val width = (targetW / 2) * 2
        val height = (((srcH * scale).toInt()).coerceAtLeast(2) / 2) * 2

        surfaceTextureHelper = SurfaceTextureHelper.create("RemoteBhiCapture", eglBase.eglBaseContext)
        videoCapturer = ScreenCapturerAndroid(
            permissionIntent,
            object : MediaProjection.Callback() {
                override fun onStop() {
                    mainHandler.post { onSessionStopped() }
                }
            },
        )
        videoSource = factory?.createVideoSource(true)
        videoCapturer?.initialize(surfaceTextureHelper, context.applicationContext, videoSource?.capturerObserver)
        videoCapturer?.startCapture(width, height, activeQuality.fps)

        localVideoTrack = factory?.createVideoTrack("REMOTE_BHI_SCREEN", videoSource)
        localVideoTrack?.setEnabled(true)
        localVideoTrack?.let { track ->
            val sender = peerConnection?.addTrack(track, listOf("REMOTE_BHI_STREAM"))
            videoSender = sender
            applySenderQuality(activeQuality)
        }
        mainHandler.post { onStatusChange("Sharing screen (waiting for viewer...)") }
    }

    private fun ensureOfferSent() {
        val pc = peerConnection ?: return
        val existingLocal = pc.localDescription
        if (existingLocal != null && existingLocal.type == SessionDescription.Type.OFFER) {
            signalingClient?.sendSignal("offer", mapOf("sdp" to existingLocal.description))
            offerSent = true
            return
        }
        if (offerSent) return
        offerSent = true
        val constraints = MediaConstraints().apply {
            mandatory.add(MediaConstraints.KeyValuePair("OfferToReceiveVideo", "false"))
        }
        pc.createOffer(object : SdpObserver {
            override fun onCreateSuccess(sdp: SessionDescription?) {
                sdp ?: return
                pc.setLocalDescription(simpleSdpObserver(), sdp)
                signalingClient?.sendSignal("offer", mapOf("sdp" to sdp.description))
            }
            override fun onSetSuccess() {}
            override fun onCreateFailure(err: String?) {
                offerSent = false
                mainHandler.post { onStatusChange("Offer error: $err") }
            }
            override fun onSetFailure(err: String?) {}
        }, constraints)
    }

    private fun flushPendingRemoteIce() {
        val pc = peerConnection ?: return
        synchronized(iceLock) {
            remoteDescriptionSet = true
            pendingRemoteIce.forEach { pc.addIceCandidate(it) }
            pendingRemoteIce.clear()
        }
    }

    private fun handleSignal(msg: JSONObject) {
        when (msg.optString("type")) {
            "offer", "sdp_offer" -> if (!isHost) {
                val sdpText = msg.optString("sdp")
                if (sdpText.isBlank()) return
                val remoteSdp = SessionDescription(SessionDescription.Type.OFFER, sdpText)
                peerConnection?.setRemoteDescription(object : SdpObserver {
                    override fun onCreateSuccess(p0: SessionDescription?) {}
                    override fun onSetSuccess() {
                        flushPendingRemoteIce()
                        val ansConstraints = MediaConstraints().apply {
                            mandatory.add(MediaConstraints.KeyValuePair("OfferToReceiveVideo", "true"))
                        }
                        peerConnection?.createAnswer(object : SdpObserver {
                            override fun onCreateSuccess(ans: SessionDescription?) {
                                ans ?: return
                                peerConnection?.setLocalDescription(simpleSdpObserver(), ans)
                                signalingClient?.sendSignal("answer", mapOf("sdp" to ans.description))
                            }
                            override fun onSetSuccess() {}
                            override fun onCreateFailure(err: String?) { mainHandler.post { onStatusChange("Answer error: $err") } }
                            override fun onSetFailure(err: String?) {}
                        }, ansConstraints)
                    }
                    override fun onCreateFailure(p0: String?) {}
                    override fun onSetFailure(err: String?) { mainHandler.post { onStatusChange("Remote SDP error: $err") } }
                }, remoteSdp)
            }
            "viewer_ready" -> if (isHost && isSocketOpen) {
                ensureOfferSent()
            }
            "answer", "sdp_answer" -> if (isHost) {
                val sdpText = msg.optString("sdp")
                if (sdpText.isBlank()) return
                val remoteSdp = SessionDescription(SessionDescription.Type.ANSWER, sdpText)
                peerConnection?.setRemoteDescription(object : SdpObserver {
                    override fun onCreateSuccess(p0: SessionDescription?) {}
                    override fun onSetSuccess() {
                        flushPendingRemoteIce()
                    }
                    override fun onCreateFailure(p0: String?) {}
                    override fun onSetFailure(err: String?) { mainHandler.post { onStatusChange("Answer SDP error: $err") } }
                }, remoteSdp)
            }
            "ice_candidate" -> {
                val candObj = msg.optJSONObject("candidate") ?: return
                val cand = IceCandidate(
                    candObj.optString("sdpMid"),
                    candObj.optInt("sdpMLineIndex"),
                    candObj.optString("candidate"),
                )
                synchronized(iceLock) {
                    if (remoteDescriptionSet) {
                        peerConnection?.addIceCandidate(cand)
                    } else {
                        pendingRemoteIce.add(cand)
                    }
                }
            }
            "remote_tap" -> if (isHost) {
                val x = msg.optDouble("x", -1.0).toFloat()
                val y = msg.optDouble("y", -1.0).toFloat()
                if (x in 0f..1f && y in 0f..1f) {
                    RemoteAssistAccessibilityService.instance?.performRemoteTap(x, y)
                }
            }
            "remote_swipe" -> if (isHost) {
                val x1 = msg.optDouble("x1", -1.0).toFloat()
                val y1 = msg.optDouble("y1", -1.0).toFloat()
                val x2 = msg.optDouble("x2", -1.0).toFloat()
                val y2 = msg.optDouble("y2", -1.0).toFloat()
                if (x1 in 0f..1f && y1 in 0f..1f && x2 in 0f..1f && y2 in 0f..1f) {
                    RemoteAssistAccessibilityService.instance?.performRemoteSwipe(x1, y1, x2, y2)
                }
            }
            "pause" -> mainHandler.post { onStatusChange("Paused by peer") }
            "resume" -> mainHandler.post { onStatusChange("Live Connected") }
            "stop", "stop_share" -> mainHandler.post { onSessionStopped() }
            "error" -> {
                val detail = msg.optString("detail")
                if (detail.isNotBlank()) mainHandler.post { onStatusChange(detail) }
            }
        }
    }


    fun updateBitrateForQuality(quality: VideoQuality) {
        activeQuality = quality
        applySenderQuality(quality)
    }

    private fun applySenderQuality(quality: VideoQuality) {
        val s = videoSender ?: return
        runCatching {
            val params = s.parameters
            params.degradationPreference = RtpParameters.DegradationPreference.MAINTAIN_RESOLUTION
            params.encodings.forEach { enc ->
                enc.maxBitrateBps = quality.maxBitrateBps
                enc.minBitrateBps = quality.minBitrateBps
                enc.maxFramerate = quality.fps
            }
            s.parameters = params
        }
    }

    fun setPaused(paused: Boolean) {
        isPaused = paused
        localVideoTrack?.setEnabled(!paused)
        signalingClient?.sendSignal(if (paused) "pause" else "resume")
    }

    private fun sendControlPayload(type: String, data: Map<String, Any?>) {
        val dc = controlChannel
        if (dc != null && dc.state() == DataChannel.State.OPEN) {
            val json = JSONObject().apply {
                put("type", type)
                data.forEach { (k, v) -> put(k, v) }
            }
            val buf = ByteBuffer.wrap(json.toString().toByteArray(Charsets.UTF_8))
            dc.send(DataChannel.Buffer(buf, false))
        } else {
            signalingClient?.sendSignal(type, data)
        }
    }

    fun sendRemoteTap(normX: Float, normY: Float) {
        sendControlPayload("remote_tap", mapOf("x" to normX, "y" to normY))
    }

    fun sendRemoteSwipe(x1: Float, y1: Float, x2: Float, y2: Float) {
        sendControlPayload("remote_swipe", mapOf("x1" to x1, "y1" to y1, "x2" to x2, "y2" to y2))
    }

    fun stop() {
        runCatching { signalingClient?.sendSignal("stop") }
        runCatching { controlChannel?.close() }
        runCatching { signalingClient?.disconnect() }
        runCatching { videoCapturer?.stopCapture() }
        runCatching { videoCapturer?.dispose() }
        runCatching { videoSource?.dispose() }
        runCatching { surfaceTextureHelper?.dispose() }
        runCatching { peerConnection?.close() }
        runCatching { peerConnection?.dispose() }
        runCatching { factory?.dispose() }
        runCatching { eglBase.release() }
        RemoteAssistAccessibilityService.sessionConsentGranted = false
    }

    private fun simpleSdpObserver() = object : SdpObserver {
        override fun onCreateSuccess(p0: SessionDescription?) {}
        override fun onSetSuccess() {}
        override fun onCreateFailure(p0: String?) {}
        override fun onSetFailure(p0: String?) {}
    }
}

fun SurfaceViewRenderer.attachRemoteTrack(eglBase: EglBase, track: VideoTrack?) {
    track ?: return
    runCatching {
        init(eglBase.eglBaseContext, null)
        setScalingType(RendererCommon.ScalingType.SCALE_ASPECT_FIT)
        setMirror(false)
        setEnableHardwareScaler(true)
        track.setEnabled(true)
        track.addSink(this)
    }
}
