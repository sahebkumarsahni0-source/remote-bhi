package com.remotebhi.app.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

val RemoteBhiBlue = Color(0xFF1D4ED8)
val RemoteBhiBlueDark = Color(0xFF1E40AF)
val RemoteBhiBlueLight = Color(0xFF60A5FA)
val SurfaceLight = Color(0xFFF8FAFC)
val SurfaceDark = Color(0xFF0F172A)

private val LightColors = lightColorScheme(
    primary = RemoteBhiBlue,
    onPrimary = Color.White,
    secondary = RemoteBhiBlueDark,
    background = SurfaceLight,
    surface = Color.White,
    onBackground = Color(0xFF0F172A),
    onSurface = Color(0xFF0F172A),
)

private val DarkColors = darkColorScheme(
    primary = RemoteBhiBlueLight,
    onPrimary = Color(0xFF0F172A),
    secondary = RemoteBhiBlue,
    background = SurfaceDark,
    surface = Color(0xFF1E293B),
    onBackground = Color(0xFFF8FAFC),
    onSurface = Color(0xFFF8FAFC),
)

@Composable
fun RemoteBhiTheme(
    darkTheme: Boolean = isSystemInDarkTheme(),
    content: @Composable () -> Unit,
) {
    MaterialTheme(
        colorScheme = if (darkTheme) DarkColors else LightColors,
        content = content,
    )
}
