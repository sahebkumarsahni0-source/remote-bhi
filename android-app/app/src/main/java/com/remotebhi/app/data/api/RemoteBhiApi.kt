package com.remotebhi.app.data.api

import android.content.Context
import okhttp3.OkHttpClient
import retrofit2.Response
import retrofit2.Retrofit
import retrofit2.converter.gson.GsonConverterFactory
import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.Header
import retrofit2.http.POST
import retrofit2.http.Path
import java.util.concurrent.TimeUnit

data class LoginRequest(val identifier: String, val password: String, val device_uuid: String? = null)
data class GoogleLoginRequest(val id_token: String, val full_name: String? = null, val device_uuid: String? = null)
data class RefreshTokenRequest(val refresh: String)
data class RefreshTokenResponse(val access: String)
data class EmailRegisterRequest(
    val email: String,
    val password: String,
    val full_name: String,
    val dpdp_consent_accepted: Boolean = true,
)
data class TokenPair(val access: String, val refresh: String)
data class UserSummary(
    val id: String? = null,
    val email: String? = null,
    val full_name: String? = null,
    val role: String? = null,
    val is_staff: Boolean = false,
)
data class AuthResponse(val tokens: TokenPair, val user: UserSummary? = null)

data class DeviceRegisterRequest(
    val device_uuid: String,
    val device_name: String,
    val os_version: String,
    val app_version: String = "1.1.0",
    val supports_accessibility: Boolean = true,
)
data class RegisteredDeviceResponse(val id: String, val device_uuid: String, val device_name: String)

data class GenerateCodeRequest(val device_id: String)
data class ConnectionCodeResponse(val id: String, val code: String, val seconds_remaining: Int)
data class ConnectRequest(val code: String, val helper_device_id: String? = null, val resolution_quality: String = "FHD_1080")
data class SupportSessionResponse(
    val id: String,
    val status: String,
    val host_email: String? = null,
    val helper_email: String? = null,
    val resolution_quality: String? = null,
    val created_at: String? = null,
    val duration_seconds: Int? = null,
)
data class RequestConnectionEnvelope(
    val message: String? = null,
    val session: SupportSessionResponse,
)
data class RespondRequest(val action: String, val screen_share_consent_given: Boolean)
data class DisconnectRequest(val reason: String = "Stopped by user")
data class IceServersResponse(val ice_servers: List<Map<String, Any>>, val ttl_seconds: Int)

data class SubscriptionStatusResponse(
    val active: Boolean = false,
    val is_admin_free_tier: Boolean = false,
    val has_remote_control: Boolean = false,
    val can_request_session: Boolean = true,
    val free_trial_used: Int = 0,
    val free_trial_remaining: Int = 1,
    val status_label: String? = null,
)
data class SubscriptionPlanDto(
    val tier: String,
    val name: String,
    val price_inr: String,
    val monthly_session_limit: Int,
)
data class CheckoutOrderRequest(val tier: String, val payment_method: String = "UPI")
data class CheckoutOrderResponse(
    val payment: Map<String, Any>? = null,
    val gateway: Map<String, Any>? = null,
    val payment_url: String? = null,
    val payment_error: String? = null,
)

interface RemoteBhiApi {
    @POST("auth/login/")
    suspend fun login(@Body body: LoginRequest): Response<AuthResponse>

    @POST("auth/google/")
    suspend fun googleLogin(@Body body: GoogleLoginRequest): Response<AuthResponse>

    @POST("auth/token/refresh/")
    suspend fun refreshToken(@Body body: RefreshTokenRequest): Response<RefreshTokenResponse>

    @POST("auth/register/email/")
    suspend fun registerEmail(@Body body: EmailRegisterRequest): Response<AuthResponse>

    @POST("auth/devices/register/")
    suspend fun registerDevice(
        @Header("Authorization") bearer: String,
        @Body body: DeviceRegisterRequest,
    ): Response<RegisteredDeviceResponse>

    @POST("connections/codes/generate/")
    suspend fun generateCode(
        @Header("Authorization") bearer: String,
        @Body body: GenerateCodeRequest,
    ): Response<ConnectionCodeResponse>

    @POST("connections/request/")
    suspend fun requestConnection(
        @Header("Authorization") bearer: String,
        @Body body: ConnectRequest,
    ): Response<RequestConnectionEnvelope>

    @GET("connections/sessions/pending/")
    suspend fun getPendingRequests(
        @Header("Authorization") bearer: String,
    ): Response<List<SupportSessionResponse>>

    @GET("connections/sessions/")
    suspend fun getSessionHistory(
        @Header("Authorization") bearer: String,
    ): Response<List<SupportSessionResponse>>

    @GET("connections/sessions/{sessionId}/")
    suspend fun getSessionDetail(
        @Header("Authorization") bearer: String,
        @Path("sessionId") sessionId: String,
    ): Response<SupportSessionResponse>

    @POST("connections/sessions/{sessionId}/respond/")
    suspend fun respondToSession(
        @Header("Authorization") bearer: String,
        @Path("sessionId") sessionId: String,
        @Body body: RespondRequest,
    ): Response<SupportSessionResponse>

    @POST("connections/sessions/{sessionId}/disconnect/")
    suspend fun disconnectSession(
        @Header("Authorization") bearer: String,
        @Path("sessionId") sessionId: String,
        @Body body: DisconnectRequest,
    ): Response<Map<String, Any>>

    @GET("signaling/ice-servers/")
    suspend fun getIceServers(
        @Header("Authorization") bearer: String,
    ): Response<IceServersResponse>

    @GET("subscriptions/plans/")
    suspend fun getPlans(): Response<List<SubscriptionPlanDto>>

    @GET("subscriptions/current/")
    suspend fun getCurrentSubscription(
        @Header("Authorization") bearer: String,
    ): Response<SubscriptionStatusResponse>

    @POST("subscriptions/checkout/")
    suspend fun checkoutOrder(
        @Header("Authorization") bearer: String,
        @Body body: CheckoutOrderRequest,
    ): Response<CheckoutOrderResponse>
}

data class AuthSession(
    val accessToken: String,
    val refreshToken: String,
    val deviceId: String,
    val email: String,
    val isAdminFree: Boolean,
)

object ApiClient {
    private const val PREFS_NAME = "remote_bhi_prefs"
    private const val KEY_SERVER_URL = "server_url"
    private const val DEFAULT_SERVER_URL = "https://remote-bhi-backend.onrender.com"

    private const val KEY_ACCESS_TOKEN = "access_token"
    private const val KEY_REFRESH_TOKEN = "refresh_token"
    private const val KEY_DEVICE_ID = "device_id"
    private const val KEY_USER_EMAIL = "user_email"
    private const val KEY_IS_ADMIN = "is_admin_free"
    private const val KEY_VIDEO_QUALITY = "video_quality"

    fun saveAuthSession(
        context: Context,
        token: String,
        deviceId: String,
        email: String,
        isAdminFree: Boolean,
        refreshToken: String = "",
    ) {
        val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        val editor = prefs.edit()
            .putString(KEY_ACCESS_TOKEN, token)
            .putString(KEY_DEVICE_ID, deviceId)
            .putString(KEY_USER_EMAIL, email)
            .putBoolean(KEY_IS_ADMIN, isAdminFree)
        if (refreshToken.isNotBlank()) {
            editor.putString(KEY_REFRESH_TOKEN, refreshToken)
        }
        editor.apply()
    }

    fun updateAccessToken(context: Context, newAccessToken: String) {
        context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .edit()
            .putString(KEY_ACCESS_TOKEN, newAccessToken)
            .apply()
    }

    fun getAuthSession(context: Context): AuthSession? {
        val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        val token = prefs.getString(KEY_ACCESS_TOKEN, "") ?: ""
        val devId = prefs.getString(KEY_DEVICE_ID, "") ?: ""
        if (token.isBlank() || devId.isBlank()) return null
        return AuthSession(
            accessToken = token,
            refreshToken = prefs.getString(KEY_REFRESH_TOKEN, "") ?: "",
            deviceId = devId,
            email = prefs.getString(KEY_USER_EMAIL, "") ?: "",
            isAdminFree = prefs.getBoolean(KEY_IS_ADMIN, false),
        )
    }

    fun clearAuthSession(context: Context) {
        context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .edit()
            .remove(KEY_ACCESS_TOKEN)
            .remove(KEY_REFRESH_TOKEN)
            .remove(KEY_DEVICE_ID)
            .remove(KEY_USER_EMAIL)
            .remove(KEY_IS_ADMIN)
            .apply()
    }

    fun saveVideoQuality(context: Context, qualityName: String) {
        context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .edit()
            .putString(KEY_VIDEO_QUALITY, qualityName)
            .apply()
    }

    fun getSavedVideoQuality(context: Context): String {
        return context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .getString(KEY_VIDEO_QUALITY, "FHD_1080") ?: "FHD_1080"
    }

    fun getSavedServerUrl(context: Context): String {
        val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        val saved = prefs.getString(KEY_SERVER_URL, DEFAULT_SERVER_URL) ?: DEFAULT_SERVER_URL
        if (saved.startsWith("http://192.168.") || saved.startsWith("http://10.")) {
            return DEFAULT_SERVER_URL
        }
        return saved
    }

    fun saveServerUrl(context: Context, rawUrl: String): String {
        val normalized = normalizeBaseUrl(rawUrl)
        context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .edit()
            .putString(KEY_SERVER_URL, normalized)
            .apply()
        return normalized
    }

    fun normalizeBaseUrl(raw: String): String {
        val trimmed = raw.trim().trimEnd('/')
        if (trimmed.isEmpty()) return DEFAULT_SERVER_URL
        return if (trimmed.startsWith("http://") || trimmed.startsWith("https://")) trimmed else "http://$trimmed"
    }

    fun toApiBaseUrl(serverRoot: String): String = "${normalizeBaseUrl(serverRoot)}/api/v1/"

    fun toWsBaseUrl(serverRoot: String): String {
        val root = normalizeBaseUrl(serverRoot)
        val wsRoot = when {
            root.startsWith("https://") -> "wss://" + root.removePrefix("https://")
            root.startsWith("http://") -> "ws://" + root.removePrefix("http://")
            else -> "ws://$root"
        }
        return "$wsRoot/ws/signaling/"
    }

    fun create(serverRoot: String): RemoteBhiApi {
        val okHttp = OkHttpClient.Builder()
            .connectTimeout(35, TimeUnit.SECONDS)
            .readTimeout(40, TimeUnit.SECONDS)
            .build()
        return Retrofit.Builder()
            .baseUrl(toApiBaseUrl(serverRoot))
            .client(okHttp)
            .addConverterFactory(GsonConverterFactory.create())
            .build()
            .create(RemoteBhiApi::class.java)
    }

    suspend fun tryRefreshAccessToken(context: Context, serverRoot: String): String? {
        val refresh = getAuthSession(context)?.refreshToken.orEmpty()
        if (refresh.isBlank()) return null
        return runCatching {
            val resp = create(serverRoot).refreshToken(RefreshTokenRequest(refresh))
            val newAccess = resp.body()?.access
            if (resp.isSuccessful && !newAccess.isNullOrBlank()) {
                updateAccessToken(context, newAccess)
                newAccess
            } else {
                null
            }
        }.getOrNull()
    }
}
