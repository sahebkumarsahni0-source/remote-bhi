package com.remotebhi.app.webrtc

import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import org.json.JSONObject

class SignalingClient(
    private val wsBaseUrl: String,
    private val sessionId: String,
    private val accessToken: String,
    private val onSignalReceived: (JSONObject) -> Unit,
    private val onClosed: (String) -> Unit,
    private val onOpen: () -> Unit = {},
) {
    private val client = OkHttpClient()
    private var webSocket: WebSocket? = null

    fun connect() {
        val url = "${wsBaseUrl}${sessionId}/?token=${accessToken}"
        val request = Request.Builder().url(url).build()
        webSocket = client.newWebSocket(request, object : WebSocketListener() {
            override fun onOpen(webSocket: WebSocket, response: Response) {
                onOpen()
            }

            override fun onMessage(webSocket: WebSocket, text: String) {
                runCatching { JSONObject(text) }.onSuccess(onSignalReceived)
            }

            override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
                onClosed(reason.ifBlank { "Closed ($code)" })
            }

            override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
                onClosed(t.message ?: "WebSocket connection error")
            }
        })
    }

    fun sendSignal(type: String, data: Map<String, Any?> = emptyMap()) {
        val json = JSONObject().apply {
            put("type", type)
            data.forEach { (k, v) -> put(k, v) }
        }
        webSocket?.send(json.toString())
    }

    fun disconnect() {
        webSocket?.close(1000, "User disconnected")
        webSocket = null
    }
}
