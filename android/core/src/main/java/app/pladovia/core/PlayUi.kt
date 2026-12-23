// Pladovia. SPDX-License-Identifier: GPL-3.0-or-later
package app.pladovia.core

import android.graphics.BitmapFactory
import android.os.Build
import android.view.Surface
import android.view.SurfaceHolder
import android.view.SurfaceView
import android.widget.FrameLayout
import androidx.activity.compose.BackHandler
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.*
import androidx.compose.material.icons.rounded.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.FilterQuality
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import kotlinx.coroutines.delay

@Composable fun PlayScreen(s: Session, exit: () -> Unit) {
    var menu by remember { mutableStateOf(false) }
    var page by remember { mutableStateOf<String?>(null) }
    var pad by remember { mutableStateOf<TouchPad?>(null) }
    var editing by remember { mutableStateOf(false) }
    var sel by remember { mutableStateOf<TouchPad.El?>(null) }
    var surface by remember { mutableStateOf<Surface?>(null) }
    val act = LocalContext.current as? RetroActivity
    fun rate() { if (Build.VERSION.SDK_INT >= 30) runCatching { surface?.setFrameRate(act?.gameHz() ?: 60f, Surface.FRAME_RATE_COMPATIBILITY_FIXED_SOURCE) } }
    LaunchedEffect(s.highRate) { if (s.highRate) rate() }
    fun open(b: Boolean) { menu = b; if (!b) page = null; pad?.release(); Pads.release() }
    LaunchedEffect(menu, editing) { s.menuOpen = menu || editing; if (!menu) s.repaint() }
    val hot: (Hot) -> Unit = { if (it == Hot.MENU) open(!menu) else if (it == Hot.FULLSCREEN) { Cfg.set("touch_controls", !Cfg.bool("touch_controls", true)); pad?.layoutNow() } else s.action(it) }
    DisposableEffect(s) { Pads.onHot = hot; onDispose { Pads.onHot = null } }
    BackHandler { if (editing) { pad?.editing = false; editing = false } else if (page != null) page = null else open(!menu) }

    val ins = WindowInsets.safeDrawing.exclude(WindowInsets.ime); val d = LocalDensity.current; val ld = LocalLayoutDirection.current
    Box(Modifier.fillMaxSize().background(Color.Black)) {
        AndroidView({ c ->
            FrameLayout(c).apply {
                val sv = SurfaceView(c)
                sv.holder.addCallback(object : SurfaceHolder.Callback {
                    override fun surfaceCreated(h: SurfaceHolder) {}
                    override fun surfaceChanged(h: SurfaceHolder, f: Int, w: Int, ht: Int) {
                        surface = h.surface; rate()
                        s.setWindow(h.surface)
                    }
                    override fun surfaceDestroyed(h: SurfaceHolder) = s.setWindow(null)
                })
                addView(sv)
                addView(TouchPad(c, s) { Pads.onHot?.invoke(it) }.also { pad = it; it.onSelect = { e -> sel = null; sel = e } })
            }
        }, Modifier.fillMaxSize()) { pad?.insets(ins.getLeft(d, ld), ins.getTop(d), ins.getRight(d, ld), ins.getBottom(d)) }
        LaunchedEffect(s.fast, s.paused, Cfg.revision()) { pad?.invalidate() }

        Hooks.addOn?.let { if (s.ready) it.Overlay(s) }
        if (Cfg.bool("show_fps", false)) Text(s.info, Modifier.windowInsetsPadding(ins).padding(6.dp).background(Color(0x99000000), RoundedCornerShape(6.dp)).padding(6.dp, 2.dp), fontSize = 11.sp)
        var showNote by remember { mutableStateOf(false) }
        LaunchedEffect(s.noteSerial) { if (s.noteSerial > 0) { showNote = true; delay(2200); showNote = false } }
        AnimatedVisibility(showNote, Modifier.align(Alignment.TopCenter).windowInsetsPadding(ins).padding(14.dp), enter = fadeIn(), exit = fadeOut()) {
            Text(s.note, Modifier.background(Color(0xE6181B26), RoundedCornerShape(50)).border(1.dp, Color(0xFF3A4159), RoundedCornerShape(50)).padding(18.dp, 9.dp), fontSize = 14.sp) }

        if (!s.ready && s.error == null) Column(Modifier.align(Alignment.Center), horizontalAlignment = Alignment.CenterHorizontally) { CircularProgressIndicator(); Spacer(Modifier.height(14.dp)); Text(if (s.leaving) t("Closing …", "Wird beendet …") else s.progress.ifEmpty { t("Starting …", "Startet …") }, color = Dim) }
        s.error?.let { e -> Column(Modifier.align(Alignment.Center).padding(28.dp).background(Panel, RoundedCornerShape(22.dp)).padding(24.dp), horizontalAlignment = Alignment.CenterHorizontally) {
            Icon(Icons.Rounded.ErrorOutline, null, Modifier.size(42.dp), tint = Rose); Spacer(Modifier.height(10.dp)); Text(e); Spacer(Modifier.height(18.dp)); Button(exit) { Text(t("Back to the library", "Zurück zur Bibliothek")) } } }

        if (editing) EditBar(pad!!, sel, Modifier.align(Alignment.TopCenter).windowInsetsPadding(ins)) { pad?.editing = false; editing = false }
        AnimatedVisibility(menu && page == null && !(s.leaving && !s.ready), enter = fadeIn(), exit = fadeOut()) { GameMenu(s, { open(false) }, { page = it }, { open(false); editing = true; pad?.editing = true }, exit) }
        if (menu) when (val p = page) {
            null -> {}
            "states" -> StatesPage(s, { page = null }) { open(false) }
            "cheats" -> CheatsPage(s) { page = null }
            "core" -> CoreOptionsPage(s) { page = null }
            else -> Route(p, { page = null }) { page = it }
        }
    }
    LaunchedEffect(page, menu) { pad?.layoutNow() }
}

@Composable private fun EditBar(p: TouchPad, sel: TouchPad.El?, modifier: Modifier, done: () -> Unit) {
    var add by remember { mutableStateOf(false) }
    Column(modifier.padding(12.dp).background(Color(0xF0181B26), RoundedCornerShape(18.dp)).padding(12.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        Text(if (sel == null) t("Drag buttons to move them, tap to select", "Tasten ziehen zum Verschieben, antippen zum Auswählen") else sel.id.let { id -> Hot.entries.firstOrNull { it.name == id }?.label ?: id }, fontSize = 13.sp, color = Dim)
        Row(Modifier.padding(top = 8.dp), Arrangement.spacedBy(6.dp), Alignment.CenterVertically) {
            FilledTonalIconButton({ p.resize(1 / 1.1f) }, enabled = sel != null) { Icon(Icons.Rounded.Remove, t("Smaller", "Kleiner")) }
            FilledTonalIconButton({ p.resize(1.1f) }, enabled = sel != null) { Icon(Icons.Rounded.Add, t("Larger", "Größer")) }
            FilledTonalIconButton({ sel?.let { p.toggle(it.id) } }, enabled = sel != null) { Icon(Icons.Rounded.Delete, t("Remove", "Entfernen")) }
            FilledTonalIconButton({ add = true }) { Icon(Icons.Rounded.AddCircle, t("Add button", "Taste hinzufügen")) }
            FilledTonalIconButton({ p.resetLayout() }) { Icon(Icons.Rounded.RestartAlt, t("Reset", "Zurücksetzen")) }
            FilledIconButton(done) { Icon(Icons.Rounded.Check, t("Done", "Fertig")) }
        }
    }
    if (add) Pick(t("Add button", "Taste hinzufügen"), (listOf("DPAD" to t("D-pad", "Steuerkreuz")) + Btn.entries.filter { it.ordinal !in 4..7 }.map { it.name to it.label } + Hot.entries.map { it.name to it.label }).filter { !p.has(it.first) }, null, { add = false }) { add = false; p.toggle(it) }
}

@Composable private fun Quick(icon: ImageVector, label: String, on: Boolean = false, enabled: Boolean = true, onClick: () -> Unit) =
    Column(Modifier.width(92.dp).tap(RoundedCornerShape(18.dp), enabled, onClick).background(if (on) Violet else Panel2).padding(6.dp, 12.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        val c = if (on) Night else if (enabled) Color(0xFFE6E9F5) else Dim.copy(alpha = .4f)
        Icon(icon, null, tint = c); Spacer(Modifier.height(5.dp)); Text(label, fontSize = 12.sp, color = c, maxLines = 1)
    }

@Composable private fun GameMenu(s: Session, close: () -> Unit, go: (String) -> Unit, edit: () -> Unit, exit: () -> Unit) {
    var ask by remember { mutableStateOf(false) }
    val slot = Cfg.slot(s.game.stem)
    s.statesRev
    val time = Session.stateTime(Session.stateFile(s.game.stem, Session.slotName(slot)))
    Box(Modifier.fillMaxSize().background(Color(0xB3080A10)).tap(RoundedCornerShape(0.dp), onClick = close)) {
        Column(Modifier.align(Alignment.BottomCenter).widthIn(max = 640.dp).fillMaxWidth().fillMaxHeight(if (LocalScreenLand()) 1f else .82f).tap(RoundedCornerShape(topStart = 26.dp, topEnd = 26.dp)) {}.background(Panel)
            .windowInsetsPadding(WindowInsets.safeDrawing.only(WindowInsetsSides.Bottom + WindowInsetsSides.Horizontal)).verticalScroll(rememberScrollState()).padding(16.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f).padding(start = 4.dp)) { Text(s.game.title, fontSize = 20.sp, fontWeight = FontWeight.SemiBold, maxLines = 1); Text(s.game.sys.id + " · " + s.coreTitle, color = Dim, fontSize = 12.sp) }
                IconButton(close) { Icon(Icons.Rounded.Close, t("Close", "Schließen")) }
            }
            Spacer(Modifier.height(10.dp))
            BigButton(t("Resume game", "Weiterspielen"), Icons.Rounded.PlayArrow, Modifier.fillMaxWidth(), onClick = close)
            Spacer(Modifier.height(12.dp))
            Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), Arrangement.spacedBy(8.dp)) {
                Quick(Icons.Rounded.Save, t("Save", "Speichern")) { s.save(slot); close() }
                Quick(Icons.Rounded.Restore, t("Load", "Laden"), enabled = time > 0) { s.load(slot); close() }
                Quick(Icons.Rounded.FastForward, s.ffLabel(), s.fast) { s.action(Hot.FF_TOGGLE); close() }
                Quick(Icons.Rounded.PhotoCamera, t("Picture", "Bild")) { s.screenshot(); close() }
                if (s.game.sys.dual) Quick(Icons.Rounded.SwapVert, t("Swap", "Tauschen")) { s.action(Hot.SWAP); close() }
                Quick(Icons.Rounded.Pause, "Pause", s.paused) { s.action(Hot.PAUSE); close() }
                Quick(Icons.Rounded.RestartAlt, "Reset") { ask = true }
            }
            Group {
                Choice(t("Active slot", "Aktiver Slot"), slot, (1..SLOTS).map { it to "Slot $it" }, if (time > 0) Session.fmtDate(time) else t("empty", "leer")) { Cfg.setGame(s.game.stem, "slot", it) }
                RowItem(t("All save states", "Alle Speicherstände"), icon = Icons.Rounded.GridView) { go("states") }
                Choice(t("Fast-forward speed", "Vorspul-Tempo"), Cfg.ffSpeed, FF_STEPS.map { it to if (it == 0) t("unlimited", "unbegrenzt") else "$it×" }) { Cfg.set("ff_speed", it) }
                if (s.game.sys.dual) Choice(t("Screen layout", "Bildschirm-Layout"), s.layout, Session.LAYOUTS.map { it to Session.layoutName(it) }) { s.layout = it }
            }
            Hooks.addOn?.MenuActions(s, close)
            Group {
                RowItem(t("Cheats", "Cheats"), icon = Icons.Rounded.AutoFixHigh) { go("cheats") }
                RowItem(t("Edit touch buttons", "Touch-Tasten anpassen"), icon = Icons.Rounded.TouchApp) { edit() }
                RowItem(t("Settings", "Einstellungen"), icon = Icons.Rounded.Settings) { go("settings") }
                RowItem(t("Core options (experts)", "Kern-Optionen (Experten)"), icon = Icons.Rounded.Tune) { go("core") }
                RowItem(t("Back to the library", "Zurück zur Bibliothek"), if (Cfg.bool("resume", true)) t("Your position is remembered", "Der Stand wird gemerkt") else null, Icons.AutoMirrored.Rounded.ExitToApp) { exit() }
            }
        }
    }
    if (ask) Ask("Reset?", t("The game restarts. Progress that is not saved is lost.", "Das Spiel startet neu. Nicht gespeicherter Fortschritt geht verloren."), "Reset", true, { ask = false }) { s.reset(); close() }
}
@Composable fun LocalScreenLand(): Boolean = androidx.compose.ui.platform.LocalConfiguration.current.let { it.screenWidthDp > it.screenHeightDp }

@OptIn(ExperimentalLayoutApi::class)
@Composable private fun StatesPage(s: Session, back: () -> Unit, close: () -> Unit) {
    var pick by remember { mutableStateOf<String?>(null) }
    var del by remember { mutableStateOf<String?>(null) }
    Page(t("Save states", "Speicherstände"), back, s.game.title) {
        FlowRow(Modifier.fillMaxWidth(), Arrangement.spacedBy(12.dp), Arrangement.spacedBy(12.dp)) {
            for (n in listOf("auto") + (1..SLOTS).map { Session.slotName(it) }) {
                val f = Session.stateFile(s.game.stem, n)
                val tm = remember(s.statesRev, n) { Session.stateTime(f) }
                val img = loadImage(n, s.statesRev) { BitmapFactory.decodeFile(f.path + ".png") }
                Column(Modifier.width(156.dp).tap(RoundedCornerShape(16.dp)) { if (n != "auto" || tm > 0) pick = n }.background(Panel)) {
                    Box(Modifier.fillMaxWidth().height(if (s.game.sys.dual) 170.dp else 112.dp).background(Color.Black), Alignment.Center) {
                        if (img != null) Image(img.asImageBitmap(), null, Modifier.fillMaxSize(), contentScale = ContentScale.Fit, filterQuality = FilterQuality.Low) else Icon(Icons.Rounded.Add, null, tint = Dim) }
                    Column(Modifier.padding(11.dp, 8.dp)) { Text(if (n == "auto") t("Automatic", "Automatisch") else "Slot " + n.drop(4), fontWeight = FontWeight.Medium); Text(if (tm > 0) Session.fmtDate(tm) else t("empty", "leer"), color = Dim, fontSize = 12.sp) }
                }
            }
        }
    }
    pick?.let { n ->
        val has = Session.stateFile(s.game.stem, n).exists(); val nr = n.drop(4).toIntOrNull()
        val o = ArrayList<Pair<Int, String>>()
        if (has) o += 0 to t("Load", "Laden")
        if (nr != null) o += 1 to if (has) t("Save here (overwrite)", "Hier speichern (überschreiben)") else t("Save here", "Hier speichern")
        if (has && nr != null) o += 2 to t("Delete", "Löschen")
        Pick(if (nr == null) t("Automatic", "Automatisch") else "Slot $nr", o, null, { pick = null }) { pick = null
            when (it) { 0 -> { s.loadState(n, if (nr == null) t("Automatic state", "Auto-Stand") else "Slot $nr"); close() }; 1 -> { s.save(nr!!); close() }; else -> del = n } }
    }
    del?.let { n -> Ask(t("Delete save state?", "Speicherstand löschen?"), "Slot " + n.drop(4), t("Delete", "Löschen"), true, { del = null }) { val f = Session.stateFile(s.game.stem, n); f.delete(); java.io.File(f.path + ".png").delete(); s.touchStates() } }
}

@Composable private fun CheatsPage(s: Session, back: () -> Unit) {
    var list by remember { mutableStateOf(s.cheats.toList()) }
    var edit by remember { mutableIntStateOf(-2) }
    fun put(l: List<Cheat>) { list = l; s.setCheats(l) }
    Page("Cheats", back, s.game.title, { IconButton({ edit = -1 }) { Icon(Icons.Rounded.Add, t("Add", "Hinzufügen")) } }) {
        Text(t("Cheats can damage saves – save first. Action Replay, GameShark and CodeBreaker codes.", "Cheats können Spielstände beschädigen – vorher speichern. Action-Replay-, GameShark- und CodeBreaker-Codes."), color = Dim, fontSize = 13.sp, modifier = Modifier.padding(4.dp))
        Group {
            if (list.isEmpty()) RowItem(t("No cheats yet", "Noch keine Cheats angelegt"), enabled = false)
            list.forEachIndexed { i, ch -> RowItem(ch.name, ch.code.replace('\n', ' ').take(60), trailing = { Switch(ch.on, { v -> put(list.toMutableList().also { it[i] = ch.copy(on = v) }) }) }) { edit = i } }
        }
        Spacer(Modifier.height(12.dp)); BigButton(t("Add cheat", "Cheat hinzufügen"), Icons.Rounded.Add, Modifier.fillMaxWidth(), false) { edit = -1 }
    }
    if (edit > -2) {
        val old = list.getOrNull(edit)
        var n by remember(edit) { mutableStateOf(old?.name ?: "") }; var c by remember(edit) { mutableStateOf(old?.code ?: "") }
        AlertDialog({ edit = -2 }, containerColor = Panel, title = { Text(if (old == null) t("New cheat", "Neuer Cheat") else t("Edit cheat", "Cheat bearbeiten")) },
            text = { Column { OutlinedTextField(n, { n = it }, label = { Text("Name") }, singleLine = true); Spacer(Modifier.height(8.dp)); OutlinedTextField(c, { c = it }, label = { Text("Code") }, minLines = 3) } },
            confirmButton = { Button({ val x = Cheat(n.trim().ifEmpty { "Cheat ${list.size + 1}" }, c.trim(), old?.on ?: true); put(if (old == null) list + x else list.toMutableList().also { it[edit] = x }); edit = -2 }, enabled = c.isNotBlank()) { Text("OK") } },
            dismissButton = { if (old != null) TextButton({ put(list - old); edit = -2 }) { Text(t("Delete", "Löschen"), color = Rose) } })
    }
}

@Composable private fun CoreOptionsPage(s: Session, back: () -> Unit) {
    var rev by remember { mutableIntStateOf(0) }
    val opts = remember(rev) { s.call { Native.options() }?.map { it.split('\t') } ?: emptyList() }
    var q by remember { mutableStateOf("") }
    Page(t("Core options", "Kern-Optionen"), back, s.coreTitle, { IconButton({ Cfg.clearCoreOptions(s.coreId); s.say(t("Default values from the next start", "Standardwerte ab dem nächsten Start")); rev++ }) { Icon(Icons.Rounded.RestartAlt, t("Reset", "Zurücksetzen")) } }) {
        Text(t("Settings of the emulation core, in its own words. Some only work after a restart of the game.", "Einstellungen des Emulations-Kerns in dessen Sprache. Manche wirken erst nach einem Neustart des Spiels."), color = Dim, fontSize = 13.sp, modifier = Modifier.padding(4.dp))
        OutlinedTextField(q, { q = it }, Modifier.fillMaxWidth().padding(top = 6.dp), label = { Text(t("Filter", "Filtern")) }, singleLine = true)
        Group { for (o in opts) if (q.isBlank() || o[1].contains(q, true)) Choice(o[1].ifEmpty { o[0] }, o[2], o[3].split('|').map { it to it }) { v -> Cfg.setCoreOption(s.coreId, o[0], v); s.call { Native.setOption(o[0], v) }; rev++ } }
    }
}
