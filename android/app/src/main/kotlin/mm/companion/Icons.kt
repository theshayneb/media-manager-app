package mm.companion

import androidx.compose.material3.Icon
import androidx.compose.runtime.Composable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.size
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.graphics.vector.addPathNodes
import androidx.compose.ui.unit.dp

/** The app's line icons (one style for all; drawn here, so no icon library is needed). */
object Line {
    private fun icon(name: String, vararg paths: String): ImageVector =
        ImageVector.Builder(name, 24.dp, 24.dp, 24f, 24f).apply {
            for (d in paths) addPath(addPathNodes(d), stroke = SolidColor(Color.White), strokeLineWidth = 1.8f,
                strokeLineCap = StrokeCap.Round, strokeLineJoin = StrokeJoin.Round)
        }.build()

    val Back = icon("back", "M15 5l-7 7 7 7")
    val Refresh = icon("refresh", "M20 11a8 8 0 1 0-2.3 5.7", "M20 4v7h-7")
    val Settings = icon("settings", "M9 12a3 3 0 1 0 6 0a3 3 0 1 0 -6 0",
        "M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1 .1a2 2 0 1 1 -2.8 2.8l-.1 -.1a1.7 1.7 0 0 0 -1.8 -.3a1.7 1.7 0 0 0 -1 1.5V21a2 2 0 1 1 -4 0v-.1a1.7 1.7 0 0 0 -1.1 -1.5a1.7 1.7 0 0 0 -1.8 .3l-.1 .1a2 2 0 1 1 -2.8 -2.8l.1 -.1a1.7 1.7 0 0 0 .3 -1.8a1.7 1.7 0 0 0 -1.5 -1H3a2 2 0 1 1 0 -4h.1a1.7 1.7 0 0 0 1.5 -1.1a1.7 1.7 0 0 0 -.3 -1.8l-.1 -.1a2 2 0 1 1 2.8 -2.8l.1 .1a1.7 1.7 0 0 0 1.8 .3H9a1.7 1.7 0 0 0 1 -1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5a1.7 1.7 0 0 0 1.8 -.3l.1 -.1a2 2 0 1 1 2.8 2.8l-.1 .1a1.7 1.7 0 0 0 -.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0 -1.5 1z")
    val Crop = icon("crop", "M6 2v14a2 2 0 0 0 2 2h14", "M18 22V8a2 2 0 0 0-2-2H2")
    val Blur = icon("blur", "M9 12a3 3 0 1 0 6 0a3 3 0 1 0 -6 0", "M5 5h.01", "M12 4h.01", "M19 5h.01", "M4 12h.01",
        "M20 12h.01", "M5 19h.01", "M12 20h.01", "M19 19h.01")  // (Blur background: sharp in a haze, as the PC's)
    val Undo = icon("undo", "M9 14L4 9l5-5", "M4 9h11a5 5 0 0 1 0 10h-3")
    val Rotate = icon("rotate", "M21 12a9 9 0 1 1-3-6.7", "M21 3v6h-6")
    val Flip = icon("flip", "M12 3v18", "M8 7l-5 5 5 5V7z", "M16 7l5 5-5 5V7z")
    val FullScreen = icon("full", "M4 9V4h5", "M20 9V4h-5", "M4 15v5h5", "M20 15v5h-5")
    val ExitFullScreen = icon("exitfull", "M9 4v5H4", "M15 4v5h5", "M9 20v-5H4", "M15 20v-5h5")
    val Delete = icon("delete", "M4 7h16", "M10 11v6", "M14 11v6", "M6 7l1 13h10l1-13", "M9 7V4h6v3")
    val Folder = icon("folder", "M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z")
    val Pencil = icon("pencil", "M4 20h4L19 9l-4-4L4 16z")
    val Tag = icon("tag", "M3 12V4h8l9 9-8 8z", "M8.5 7.5a1 1 0 1 0 -0.01 0")
    val Hash = icon("hash", "M9 4L7 20", "M17 4l-2 16", "M4 9h16", "M3 15h16")
    val Calendar = icon("calendar", "M4 6h16v14H4z", "M4 10h16", "M8 3v5", "M16 3v5")
    val Compare = icon("compare", "M3 6h8v12H3z", "M13 6h8v12h-8z")
    val Check = icon("check", "M5 12l5 5 9-10")
}

@Composable
fun LineIcon(icon: ImageVector, description: String, tint: Color = Color(0xFFD8DADD), modifier: Modifier = Modifier) =
    Icon(icon, description, modifier, tint = tint)

/** A toolbar icon; long-press shows its name (the Edit screen's top bar, and the grid's while photos are selected). */
@OptIn(androidx.compose.foundation.ExperimentalFoundationApi::class)
@Composable
fun Tool(icon: ImageVector, name: String, onClick: () -> Unit) {
    val context = androidx.compose.ui.platform.LocalContext.current
    androidx.compose.foundation.layout.Box(Modifier.size(42.dp).clip(androidx.compose.foundation.shape.CircleShape)
        .combinedClickable(onClick = onClick,
            onLongClick = { android.widget.Toast.makeText(context, name, android.widget.Toast.LENGTH_SHORT).show() }),
        contentAlignment = androidx.compose.ui.Alignment.Center) { LineIcon(icon, name) }
}
