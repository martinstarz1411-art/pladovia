// Pladovia. SPDX-License-Identifier: GPL-3.0-or-later
package app.pladovia.core

import android.graphics.Bitmap
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsFocusedAsState
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.ArrowBack
import androidx.compose.material.icons.automirrored.rounded.KeyboardArrowRight
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

val Violet = Color(0xFF8B7CFF); val Teal = Color(0xFF3DD6C6); val Night = Color(0xFF0E1016); val Panel = Color(0xFF181B26); val Panel2 = Color(0xFF232838)
val Dim = Color(0xFF9AA3C2); val Rose = Color(0xFFFF6B81); val Amber = Color(0xFFFFC24B)
val Glow = Brush.linearGradient(listOf(Violet, Teal))

@Composable fun RetroTheme(content: @Composable () -> Unit) = MaterialTheme(
    colorScheme = darkColorScheme(primary = Violet, onPrimary = Color(0xFF12141D), secondary = Teal, background = Night, surface = Night, onSurface = Color(0xFFE6E9F5),
        onBackground = Color(0xFFE6E9F5), surfaceContainer = Panel, surfaceContainerLow = Panel, surfaceContainerHigh = Panel2, surfaceContainerHighest = Panel2, surfaceVariant = Panel2,
        onSurfaceVariant = Dim, outline = Color(0xFF3A4159), outlineVariant = Color(0xFF2A3044), error = Rose, primaryContainer = Color(0xFF332D66), onPrimaryContainer = Color(0xFFE2DEFF),
        secondaryContainer = Color(0xFF332D66), onSecondaryContainer = Color(0xFFE2DEFF)),
    shapes = Shapes(small = RoundedCornerShape(10.dp), medium = RoundedCornerShape(16.dp), large = RoundedCornerShape(22.dp)), content = content)

/** Visible ring for controller / keyboard use. */
@Composable fun Modifier.tap(shape: RoundedCornerShape = RoundedCornerShape(16.dp), enabled: Boolean = true, onClick: () -> Unit): Modifier {
    val src = remember { MutableInteractionSource() }
    val f by src.collectIsFocusedAsState()
    return this.clip(shape).then(if (f) Modifier.border(2.dp, Teal, shape) else Modifier).clickable(src, LocalIndicationOrNull(), enabled, onClick = onClick)
}
@Composable private fun LocalIndicationOrNull() = androidx.compose.foundation.LocalIndication.current

@Composable fun Page(title: String, back: () -> Unit, subtitle: String? = null, actions: @Composable RowScope.() -> Unit = {}, scroll: Boolean = true, body: @Composable ColumnScope.() -> Unit) {
    Column(Modifier.fillMaxSize().background(Night).windowInsetsPadding(WindowInsets.safeDrawing)) {
        Row(Modifier.fillMaxWidth().padding(8.dp, 6.dp, 12.dp, 6.dp), verticalAlignment = Alignment.CenterVertically) {
            IconButton(back) { Icon(Icons.AutoMirrored.Rounded.ArrowBack, t("Back", "Zurück")) }
            Column(Modifier.weight(1f).padding(start = 4.dp)) {
                Text(title, fontSize = 21.sp, fontWeight = FontWeight.SemiBold, maxLines = 1, overflow = TextOverflow.Ellipsis)
                if (subtitle != null) Text(subtitle, color = Dim, fontSize = 13.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
            actions()
        }
        Column(Modifier.fillMaxSize().then(if (scroll) Modifier.verticalScroll(rememberScrollState()) else Modifier).padding(horizontal = 16.dp).widthIn(max = 760.dp)) { body(); Spacer(Modifier.height(28.dp)) }
    }
}

@Composable fun Group(title: String? = null, body: @Composable ColumnScope.() -> Unit) {
    if (title != null) Text(title, color = Teal, fontSize = 13.sp, fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(6.dp, 18.dp, 0.dp, 8.dp)) else Spacer(Modifier.height(10.dp))
    Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(18.dp)).background(Panel)) { body() }
}

@Composable fun RowItem(label: String, hint: String? = null, icon: ImageVector? = null, enabled: Boolean = true, color: Color = Color.Unspecified, value: String? = null,
                        trailing: (@Composable () -> Unit)? = null, onClick: (() -> Unit)? = null) {
    val m = if (onClick != null) Modifier.tap(RoundedCornerShape(14.dp), enabled, onClick) else Modifier
    Row(m.fillMaxWidth().heightIn(min = 54.dp).padding(16.dp, 9.dp), verticalAlignment = Alignment.CenterVertically) {
        val fg = if (!enabled) Dim.copy(alpha = .5f) else color
        if (icon != null) { Icon(icon, null, tint = if (color == Color.Unspecified) (if (enabled) Violet else Dim.copy(alpha = .4f)) else fg, modifier = Modifier.size(22.dp)); Spacer(Modifier.width(14.dp)) }
        Column(Modifier.weight(1f)) {
            Text(label, color = fg, fontSize = 16.sp)
            if (!hint.isNullOrEmpty()) Text(hint, color = Dim, fontSize = 13.sp, lineHeight = 17.sp)
        }
        if (value != null) Text(value, color = Violet, fontSize = 14.sp, modifier = Modifier.padding(start = 10.dp).widthIn(max = 190.dp), maxLines = 2, overflow = TextOverflow.Ellipsis)
        if (trailing != null) { Spacer(Modifier.width(10.dp)); trailing() }
        else if (onClick != null && value == null && icon == null) Icon(Icons.AutoMirrored.Rounded.KeyboardArrowRight, null, tint = Dim)
    }
}

@Composable fun Toggle(label: String, on: Boolean, hint: String? = null, enabled: Boolean = true, set: (Boolean) -> Unit) =
    RowItem(label, hint, enabled = enabled, trailing = { Switch(on, null, enabled = enabled) }) { set(!on) }
@Composable fun CfgToggle(key: String, def: Boolean, label: String, hint: String? = null, after: () -> Unit = {}) =
    Toggle(label, Cfg.bool(key, def), hint) { Cfg.set(key, it); after() }

@Composable fun <T> Choice(label: String, value: T, options: List<Pair<T, String>>, hint: String? = null, enabled: Boolean = true, set: (T) -> Unit) {
    var open by remember { mutableStateOf(false) }
    RowItem(label, hint, enabled = enabled, value = options.firstOrNull { it.first == value }?.second ?: "$value") { open = true }
    if (open) Pick(label, options, value, { open = false }) { open = false; set(it) }
}
@OptIn(ExperimentalMaterial3Api::class)
@Composable fun <T> Pick(title: String, options: List<Pair<T, String>>, value: T?, close: () -> Unit, set: (T) -> Unit) = BasicAlertDialog(close) {
    Surface(shape = RoundedCornerShape(22.dp), color = Panel) {
        Column(Modifier.padding(8.dp, 18.dp, 8.dp, 10.dp)) {
            Text(title, fontWeight = FontWeight.SemiBold, fontSize = 18.sp, modifier = Modifier.padding(14.dp, 0.dp, 14.dp, 8.dp))
            Column(Modifier.heightIn(max = 460.dp).verticalScroll(rememberScrollState())) {
                for ((v, n) in options) Row(Modifier.tap(RoundedCornerShape(12.dp)) { set(v) }.fillMaxWidth().padding(14.dp, 12.dp), verticalAlignment = Alignment.CenterVertically) {
                    Text(n, Modifier.weight(1f), color = if (v == value) Violet else Color.Unspecified); if (v == value) Icon(Icons.Rounded.Check, null, tint = Violet, modifier = Modifier.size(20.dp))
                }
            }
        }
    }
}

@Composable fun SliderRow(label: String, value: Float, range: ClosedFloatingPointRange<Float>, steps: Int, fmt: (Float) -> String, set: (Float) -> Unit) {
    var v by remember(value) { mutableFloatStateOf(value) }
    Column(Modifier.padding(16.dp, 10.dp, 16.dp, 4.dp)) {
        Row { Text(label, Modifier.weight(1f), fontSize = 16.sp); Text(fmt(v), color = Violet, fontSize = 14.sp) }
        Slider(v, { v = it; set(it) }, valueRange = range, steps = steps)
    }
}

@Composable fun Ask(title: String, text: String, yes: String, danger: Boolean = false, close: () -> Unit, action: () -> Unit) = AlertDialog(close, containerColor = Panel,
    title = { Text(title) }, text = { Text(text, color = Dim) },
    confirmButton = { Button({ close(); action() }, colors = if (danger) ButtonDefaults.buttonColors(containerColor = Rose) else ButtonDefaults.buttonColors()) { Text(yes) } },
    dismissButton = { TextButton(close) { Text(t("Cancel", "Abbrechen")) } })

@Composable fun AskText(title: String, initial: String, label: String, multiline: Boolean = false, close: () -> Unit, done: (String) -> Unit) {
    var v by remember { mutableStateOf(initial) }
    AlertDialog(close, containerColor = Panel, title = { Text(title) }, text = { OutlinedTextField(v, { v = it }, label = { Text(label) }, singleLine = !multiline, minLines = if (multiline) 3 else 1) },
        confirmButton = { Button({ close(); done(v) }, enabled = v.isNotBlank()) { Text("OK") } }, dismissButton = { TextButton(close) { Text(t("Cancel", "Abbrechen")) } })
}

@Composable fun Pill(text: String, on: Boolean, icon: ImageVector? = null, onClick: () -> Unit) {
    val sh = RoundedCornerShape(50)
    Row(Modifier.tap(sh, onClick = onClick).background(if (on) Violet else Panel, sh).padding(15.dp, 9.dp), verticalAlignment = Alignment.CenterVertically) {
        val c = if (on) Color(0xFF12141D) else Dim
        if (icon != null) { Icon(icon, null, tint = c, modifier = Modifier.size(17.dp)); Spacer(Modifier.width(6.dp)) }
        Text(text, color = c, fontSize = 14.sp, fontWeight = FontWeight.Medium)
    }
}

@Composable fun BigButton(text: String, icon: ImageVector, modifier: Modifier = Modifier, main: Boolean = true, enabled: Boolean = true, onClick: () -> Unit) {
    val sh = RoundedCornerShape(16.dp)
    Row(modifier.tap(sh, enabled, onClick).then(if (main && enabled) Modifier.background(Glow, sh) else Modifier.background(Panel2, sh)).padding(16.dp, 14.dp), Arrangement.Center, Alignment.CenterVertically) {
        val c = if (main && enabled) Color(0xFF12141D) else if (enabled) Color(0xFFE6E9F5) else Dim.copy(alpha = .5f)
        Icon(icon, null, tint = c, modifier = Modifier.size(21.dp)); Spacer(Modifier.width(8.dp)); Text(text, color = c, fontWeight = FontWeight.SemiBold, fontSize = 15.sp, maxLines = 1)
    }
}

fun fmtPlay(sec: Long): String = when { sec <= 0 -> t("not played yet", "noch nicht gespielt"); sec < 3600 -> "${maxOf(1, sec / 60)} min"; else -> "${sec / 3600} h ${sec % 3600 / 60} min" }
fun fmtSize(b: Long): String = if (b >= 1 shl 20) "${b shr 20} MB" else "${b shr 10} KB"

/** Loads a picture away from the main thread. */
@Composable fun loadImage(vararg keys: Any?, f: () -> Bitmap?): Bitmap? {
    val r = remember(*keys) { mutableStateOf<Bitmap?>(null) }
    LaunchedEffect(*keys) { r.value = kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.IO) { runCatching { f() }.getOrNull() } }
    return r.value
}
