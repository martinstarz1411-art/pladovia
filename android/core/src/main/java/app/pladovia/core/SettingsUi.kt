// Pladovia. SPDX-License-Identifier: GPL-3.0-or-later
package app.pladovia.core

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.SystemClock
import android.view.InputDevice
import android.view.KeyEvent
import android.view.MotionEvent
import android.view.Window
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.DialogWindowProvider
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.File
import java.util.zip.ZipEntry
import java.util.zip.ZipInputStream
import java.util.zip.ZipOutputStream

@Composable fun Route(r: String, back: () -> Unit, go: (String) -> Unit) = when {
    r == "settings" -> SettingsPage(back, go)
    r == "controls" -> ControlsPage(back, go)
    r.startsWith("bind:") -> BindPage(r, back)
    r.startsWith("pad:") -> PadPage(r.drop(4).toInt(), back)
    r == "folders" -> FoldersPage(back)
    r == "about" -> AboutPage(back, go)
    r.startsWith("text:") -> TextPage(r.drop(5), back)
    else -> Hooks.addOn?.Screen(r, back) ?: Unit
}

@Composable private fun SettingsPage(back: () -> Unit, go: (String) -> Unit) {
    val s = Session.active
    fun paint() { s?.repaint() }
    val next = t("Takes effect at the next game start", "Wirkt beim nächsten Spielstart")
    Page(t("Settings", "Einstellungen"), back) {
        Group(t("General", "Allgemein")) {
            Choice(t("Language", "Sprache"), Cfg.str("language", "auto"), listOf("auto" to t("Automatic", "Automatisch"), "en" to "English", "de" to "Deutsch")) { Cfg.set("language", it) }
            Choice(t("Screen orientation", "Bildschirm-Ausrichtung"), Cfg.str("orientation", "auto"), listOf("auto" to t("Automatic", "Automatisch"), "portrait" to t("Portrait", "Hochformat"), "landscape" to t("Landscape", "Querformat"))) { Cfg.set("orientation", it) }
            CfgToggle("resume", true, t("Remember position when leaving", "Beim Beenden Stand merken"), t("Continue exactly where you stopped", "Genau dort weiterspielen, wo du aufgehört hast"))
        }
        Group(t("Picture", "Grafik")) {
            Choice(t("Picture filter", "Bildfilter"), Cfg.filter, listOf("sharp" to t("Sharp (pixels)", "Scharf (Pixel)"), "soft" to t("Soft", "Weich"), "lcd" to t("LCD grid", "LCD-Raster"))) { Cfg.set("filter", it); paint() }
            CfgToggle("integer_scale", false, t("Whole-number scaling only", "Nur ganzzahlig skalieren"), t("All pixels have the same size, possibly with a border", "Gleichmäßig große Pixel, evtl. mit Rand"), ::paint)
            CfgToggle("behind_cutout", false, t("Use area beside the camera (landscape)", "Bereich neben der Kamera nutzen (quer)"))
            Choice(t("GB colours", "GB-Farben"), Cfg.str("gb_colors", "auto"), listOf("auto" to t("Colour", "Farbig"), "original" to t("Original green", "Original grün"), "sgb" to t("With frame (SGB)", "Mit Rahmen (SGB)")), next) { Cfg.set("gb_colors", it) }
            CfgToggle("color_correction", true, t("Colour correction (GBA/GBC display)", "Farbkorrektur (GBA/GBC-Display)"), next)
            CfgToggle("show_fps", false, t("Show frame rate", "Bildrate anzeigen"))
        }
        Group(t("Sound", "Ton")) {
            SliderRow(t("Volume", "Lautstärke"), Cfg.volume, 0f..1f, 9, { "${(it * 100).toInt()} %" }) { Cfg.set("volume", it.toDouble()); Native.soundVolume(it) }
            Choice(t("Sound buffer", "Ton-Puffer"), Cfg.int("audio_latency", 64), listOf(32 to t("32 ms (very direct)", "32 ms (sehr direkt)"), 48 to "48 ms", 64 to t("64 ms (recommended)", "64 ms (empfohlen)"), 96 to "96 ms", 128 to t("128 ms (very stable)", "128 ms (sehr stabil)"))) { Cfg.set("audio_latency", it) }
        }
        Group(t("Playing", "Spielen")) {
            Choice(t("Fast-forward speed", "Vorspul-Tempo"), Cfg.ffSpeed, FF_STEPS.map { it to if (it == 0) t("unlimited", "unbegrenzt") else "$it×" }) { Cfg.set("ff_speed", it) }
            Choice(t("Slow motion", "Zeitlupe"), Cfg.float("slowmo_speed", .5f), listOf(.25f to "25 %", .5f to "50 %", .75f to "75 %")) { Cfg.set("slowmo_speed", it.toDouble()) }
            CfgToggle("rewind", true, t("Rewind", "Zurückspulen"), t("GB, GBC and GBA only", "Nur GB, GBC und GBA"))
            CfgToggle("alt_core", false, t("Alternative core for NDS (DeSmuME)", "Alternativer Kern für NDS (DeSmuME)"), t("Slower. Save states of the cores are not interchangeable.", "Langsamer. Speicherstände der Kerne sind nicht austauschbar."))
        }
        Group(t("Touch buttons", "Touch-Tasten")) {
            CfgToggle("touch_controls", true, t("Show touch buttons", "Touch-Tasten anzeigen"), t("Without buttons, tapping the picture opens the menu", "Ohne Tasten öffnet Tippen aufs Bild das Menü"))
            CfgToggle("haptics", true, t("Vibration feedback", "Vibration beim Tippen"))
            CfgToggle("touch_diagonals", true, t("Diagonal directions", "Diagonale Richtungen"))
            SliderRow(t("Button size", "Tastengröße"), Cfg.float("touch_size", 1f), .7f..1.3f, 11, { "${(it * 100).toInt()} %" }) { Cfg.set("touch_size", it.toDouble()) }
            SliderRow(t("Visibility", "Sichtbarkeit"), Cfg.float("touch_opacity", .7f), .1f..1f, 8, { "${(it * 100).toInt()} %" }) { Cfg.set("touch_opacity", it.toDouble()) }
        }
        Group(t("Controls", "Steuerung")) { RowItem(t("Controllers and keyboard", "Controller und Tastatur"), t("Assign buttons, profiles, set-up", "Tasten belegen, Belegungen, Einrichtung"), Icons.Rounded.SportsEsports) { go("controls") } }
        Group(t("Files", "Dateien")) {
            RowItem(t("Game folders", "Spiele-Ordner"), icon = Icons.Rounded.Folder) { go("folders") }
            BackupRows()
        }
        Group { RowItem(t("About, licences, privacy", "Über, Lizenzen, Datenschutz"), icon = Icons.Rounded.Info) { go("about") } }
    }
}

private val BACKUP = listOf("saves", "states", "cheats", "covers", "screenshots")
@Composable private fun BackupRows() {
    val c = LocalContext.current; val scope = rememberCoroutineScope()
    var msg by remember { mutableStateOf<String?>(null) }
    var ask by remember { mutableStateOf<Uri?>(null) }
    val running = Session.active != null
    val exp = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/zip")) { u -> if (u != null) scope.launch { msg = "…"; msg = withContext(Dispatchers.IO) { runCatching { backup(c, u) }.fold({ t("$it files saved", "$it Dateien gesichert") }, { t("Failed: ", "Fehlgeschlagen: ") + it.message }) } } }
    val imp = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { u -> ask = u }
    val shots = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/zip")) { u -> if (u != null) scope.launch { msg = withContext(Dispatchers.IO) { runCatching { backup(c, u, listOf("screenshots")) }.fold({ t("$it files saved", "$it Dateien gesichert") }, { t("Failed: ", "Fehlgeschlagen: ") + it.message }) } } }
    RowItem(t("Back up everything", "Alles sichern"), msg ?: t("Saves, save states, cheats, covers and pictures as a ZIP file", "Spielstände, Speicherstände, Cheats, Titelbilder und Screenshots als ZIP"), Icons.Rounded.Archive) { exp.launch("Pladovia-Backup.zip") }
    RowItem(t("Restore a backup", "Sicherung einspielen"), if (running) t("Close the game first", "Dazu erst das Spiel beenden") else t("Also saves/ and states/ of the Windows version", "Auch saves/ und states/ der Windows-Version"), Icons.Rounded.Unarchive, enabled = !running) { imp.launch(arrayOf("application/zip", "application/octet-stream")) }
    RowItem(t("Export screenshots", "Screenshots exportieren"), icon = Icons.Rounded.PhotoLibrary, enabled = !Dirs.screenshots.list().isNullOrEmpty()) { shots.launch("Pladovia-Screenshots.zip") }
    ask?.let { u -> Ask(t("Restore backup?", "Sicherung einspielen?"), t("Files with the same name are replaced. Replaced saves are kept as a dated copy.", "Gleichnamige Dateien werden ersetzt. Ersetzte Spielstände bleiben als datierte Kopie erhalten."), t("Restore", "Einspielen"), false, { ask = null }) {
        scope.launch { msg = withContext(Dispatchers.IO) { runCatching { restore(c, u) }.fold({ t("$it files restored", "$it Dateien eingespielt") }, { t("Failed: ", "Fehlgeschlagen: ") + it.message }) }; Lib.rev++ } } }
}
fun backup(c: Context, u: Uri, what: List<String> = BACKUP): Int {
    Session.settle(); var n = 0
    ZipOutputStream(c.contentResolver.openOutputStream(u, "wt")!!.buffered(1 shl 16)).use { z -> z.setLevel(1)
        for (d in what) File(Dirs.root, d).walkTopDown().filter { it.isFile && !it.name.endsWith(".tmp") }.forEach { f -> z.putNextEntry(ZipEntry(f.relativeTo(Dirs.root).invariantSeparatorsPath)); f.inputStream().use { it.copyTo(z) }; z.closeEntry(); n++ } }
    return n
}
fun restore(c: Context, u: Uri): Int {
    var n = 0; val stamp = java.text.SimpleDateFormat("yyyyMMdd_HHmmss", java.util.Locale.US).format(java.util.Date())
    ZipInputStream(c.contentResolver.openInputStream(u)!!.buffered(1 shl 16)).use { z ->
        while (true) { val e = z.nextEntry ?: break
            if (e.isDirectory) continue
            val parts = e.name.replace('\\', '/').split('/'); val i = parts.indexOfFirst { it in BACKUP }
            if (i < 0 || parts.any { it == ".." }) continue
            val dst = File(Dirs.root, parts.drop(i).joinToString("/"))
            if (!dst.canonicalPath.startsWith(Dirs.root.canonicalPath + File.separator)) continue
            if (dst.exists() && dst.extension == "srm" && dst.parentFile == Dirs.saves) dst.copyTo(File(Dirs.backups, dst.nameWithoutExtension + "_$stamp.srm"), true)
            dst.parentFile?.mkdirs(); val tmp = File(dst.path + ".tmp"); tmp.outputStream().use { z.copyTo(it) }; dst.delete(); check(tmp.renameTo(dst)); n++ } }
    check(n > 0) { t("no matching files in this ZIP", "keine passenden Dateien in dieser ZIP") }
    return n
}

@Composable private fun FoldersPage(back: () -> Unit) {
    val c = LocalContext.current; val scope = rememberCoroutineScope()
    val add = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocumentTree()) { u -> if (u != null) { c.contentResolver.takePersistableUriPermission(u, Intent.FLAG_GRANT_READ_URI_PERMISSION); Cfg.setList("folders", (Cfg.list("folders") + u.toString()).distinct()); scope.launch { Lib.refresh(c) } } }
    Page(t("Game folders", "Spiele-Ordner"), back) {
        Text(t("The app only reads the folders that you choose here, including subfolders.", "Die App liest nur die Ordner, die du hier auswählst (mit Unterordnern)."), color = Dim, fontSize = 13.sp, modifier = Modifier.padding(4.dp))
        Group {
            RowItem(t("App folder", "App-Ordner"), Dirs.games.path)
            for (f in Cfg.list("folders")) RowItem(Uri.parse(f).lastPathSegment?.substringAfterLast(':')?.ifEmpty { null } ?: f, trailing = { IconButton({ runCatching { c.contentResolver.releasePersistableUriPermission(Uri.parse(f), Intent.FLAG_GRANT_READ_URI_PERMISSION) }; Cfg.setList("folders", Cfg.list("folders") - f); scope.launch { Lib.refresh(c) } }) { Icon(Icons.Rounded.Close, t("Remove", "Entfernen")) } })
        }
        Spacer(Modifier.height(12.dp)); BigButton(t("Add folder", "Ordner hinzufügen"), Icons.Rounded.CreateNewFolder, Modifier.fillMaxWidth(), false) { add.launch(null) }
    }
}

// ==================================================================== controls
@Composable private fun ControlsPage(back: () -> Unit, go: (String) -> Unit) {
    var ask by remember { mutableStateOf("") }
    Page(t("Controllers and keyboard", "Controller und Tastatur"), back) {
        Group(t("Connected", "Verbunden")) {
            val l = remember(Cfg.revision()) { Pads.list() }
            if (l.isEmpty()) RowItem(t("No controller connected", "Kein Controller verbunden"), t("Connect by USB or pair it in the Bluetooth settings of the phone", "Per USB anschließen oder in den Bluetooth-Einstellungen des Handys koppeln"), Icons.Rounded.SportsEsports, false)
            for (d in l) RowItem(d.name, if (Pads.custom(d) != null) t("Own set-up", "Eigene Einrichtung") else t("Recognised automatically", "Automatisch erkannt"), Icons.Rounded.SportsEsports) { go("pad:${d.id}") }
            SliderRow(t("Stick dead zone", "Stick-Totzone"), Cfg.float("controller_deadzone", .4f), .1f..0.8f, 13, { "${(it * 100).toInt()} %" }) { Cfg.set("controller_deadzone", it.toDouble()) }
            Choice(t("Confirm button in menus", "Bestätigen-Knopf im Menü"), Cfg.str("menu_confirm", "bottom"), listOf("bottom" to t("Bottom", "Unten"), "right" to t("Right", "Rechts"))) { Cfg.set("menu_confirm", it) }
        }
        Group("Controller") { RowItem(t("Game buttons", "Spieltasten")) { go("bind:pad:game") }; RowItem(t("App functions", "App-Funktionen")) { go("bind:pad:hot") } }
        Group(t("Keyboard", "Tastatur")) { RowItem(t("Game buttons", "Spieltasten")) { go("bind:keys:game") }; RowItem(t("App functions", "App-Funktionen"), t("1–9, 0: save in slot 1–10 · Ctrl + number: load", "1–9, 0: in Slot 1–10 speichern · Strg + Zahl: laden")) { go("bind:keys:hot") } }
        Group(t("Profiles", "Belegungen")) {
            Choice(t("Active profile", "Aktive Belegung"), Cfg.profile, Cfg.profiles().map { it to it }) { Cfg.set("profile", it) }
            RowItem(t("Save as new profile", "Als neue Belegung speichern")) { ask = "new" }
            RowItem(t("Rename profile", "Belegung umbenennen")) { ask = "ren" }
            RowItem(t("Delete profile", "Belegung löschen"), enabled = Cfg.profiles().size > 1) { ask = "del" }
            RowItem(t("Reset profile to default", "Belegung auf Standard zurücksetzen")) { ask = "std" }
        }
    }
    when (ask) {
        "new", "ren" -> AskText(if (ask == "new") t("New profile", "Neue Belegung") else t("Rename", "Umbenennen"), if (ask == "ren") Cfg.profile else "", "Name", false, { ask = "" }) { if (it.trim() !in Cfg.profiles()) { if (ask == "ren") Cfg.renameProfile(it.trim()) else Cfg.addProfile(it.trim()) } }
        "del" -> Ask(t("Delete profile?", "Belegung löschen?"), Cfg.profile, t("Delete", "Löschen"), true, { ask = "" }) { Cfg.deleteProfile() }
        "std" -> Ask(t("Reset profile?", "Belegung zurücksetzen?"), Cfg.profile, t("Reset", "Zurücksetzen"), true, { ask = "" }) { Cfg.resetProfile() }
    }
}

/** A dialog has a window of its own, so buttons, sticks and triggers never reach the activity: hand them to [Pads] while it waits for an input. */
@Composable private fun DialogInput() {
    val view = LocalView.current
    DisposableEffect(view) {
        val w = generateSequence(view.parent) { it.parent }.filterIsInstance<DialogWindowProvider>().firstOrNull()?.window
        val old = w?.callback
        if (w != null && old != null) w.callback = object : Window.Callback by old {
            override fun dispatchKeyEvent(e: KeyEvent) = Pads.capture != null && Pads.key(e, false) || old.dispatchKeyEvent(e)
            override fun dispatchGenericMotionEvent(e: MotionEvent) = Pads.capture != null && Pads.motion(e, false) || old.dispatchGenericMotionEvent(e)
        }
        onDispose { if (w != null && old != null) w.callback = old }
    }
}

@Composable private fun BindPage(route: String, back: () -> Unit) {
    val (_, kind, what) = route.split(':')
    var wait by remember { mutableStateOf<Pair<String, Boolean>?>(null) }
    var edit by remember { mutableStateOf<String?>(null) }
    fun label(a: String) = Hot.entries.firstOrNull { it.name == a }?.label ?: Btn.valueOf(a).label
    DisposableEffect(wait) {
        val w = wait
        if (w != null) Pads.capture = { k, input, _, _ -> if (k == kind) { if (input != "ESCAPE") Cfg.bindExclusive(kind, w.first, input, w.second); wait = null } }
        onDispose { Pads.capture = null }
    }
    Page(if (kind == "pad") "Controller" else t("Keyboard", "Tastatur"), back, Cfg.profile) {
        Group { for (a in if (what == "game") Btn.entries.map { it.name } else Hot.entries.map { it.name })
            RowItem(label(a), value = Cfg.binding(kind, a).joinToString(", ") { Pads.name(it) }.ifEmpty { "–" }) { edit = a } }
    }
    edit?.let { a -> Pick(label(a), listOf(0 to t("Assign", "Belegen"), 1 to t("Add a second input", "Zweite Taste hinzufügen"), 2 to t("Clear", "Leeren")), null, { edit = null }) { edit = null; if (it == 2) Cfg.bind(kind, a, emptyList()) else wait = a to (it == 1) } }
    wait?.let { w -> AlertDialog({ wait = null }, containerColor = Panel, title = { Text(label(w.first)) }, text = { DialogInput(); Text(if (kind == "pad") t("Press the button on the controller now …", "Jetzt die Taste am Controller drücken …") else t("Press the key now …", "Jetzt die Taste drücken …"), color = Dim) }, confirmButton = { TextButton({ wait = null }) { Text(t("Cancel", "Abbrechen")) } }) }
}

@Composable private fun PadPage(id: Int, back: () -> Unit) {
    val d = remember { InputDevice.getDevice(id) }
    var step by remember { mutableIntStateOf(-1) }
    val map = remember { JSONObject() }
    var last by remember { mutableLongStateOf(0L) }          // many triggers report a button and an axis for one press
    if (d == null) { LaunchedEffect(Unit) { back() }; return }
    fun finish() { Pads.setCustom(d, map); step = -1 }
    fun advance() { if (step + 1 >= Pads.SETUP.size) finish() else step++ }
    DisposableEffect(step) {
        if (step >= 0) Pads.capture = { k, _, raw, dev -> if (k == "pad" && dev?.id == d.id && !map.has(raw) && SystemClock.uptimeMillis() - last > 250) { last = SystemClock.uptimeMillis(); map.put(raw, Pads.SETUP[step]); advance() } }
        onDispose { Pads.capture = null }
    }
    Page(d.name, back, Pads.devKey(d)) {
        Group {
            RowItem(t("Set up step by step", "Schritt für Schritt einrichten"), t("For controllers with wrong or missing buttons. Release sticks and triggers first.", "Für Controller mit falschen oder fehlenden Tasten. Zuerst Sticks und Trigger loslassen."), Icons.Rounded.Checklist) { map.keys().asSequence().toList().forEach { map.remove(it) }; step = 0 }
            RowItem(t("Remove own set-up", "Eigene Einrichtung zurücksetzen"), icon = Icons.Rounded.RestartAlt, enabled = Pads.custom(d) != null) { Pads.setCustom(d, null) }
        }
    }
    if (step >= 0) AlertDialog({ step = -1 }, containerColor = Panel, title = { Text("${step + 1} / ${Pads.SETUP.size}") }, text = { Column { DialogInput(); Text(t("Press on the controller:", "Am Controller drücken:"), color = Dim); Text(Pads.name(Pads.SETUP[step]), fontSize = 22.sp, fontWeight = FontWeight.SemiBold) } },
        confirmButton = { TextButton({ advance() }) { Text(t("Skip", "Überspringen")) } }, dismissButton = { TextButton({ step = -1 }) { Text(t("Cancel", "Abbrechen")) } })
}

// ==================================================================== about
fun asset(c: Context, name: String): String = runCatching { c.assets.open(name).bufferedReader().readText() }.getOrDefault("")
@Composable private fun AboutPage(back: () -> Unit, go: (String) -> Unit) {
    val c = LocalContext.current
    val v = remember { c.packageManager.getPackageInfo(c.packageName, 0).versionName }
    Page(t("About", "Über"), back) {
        Column(Modifier.fillMaxWidth().padding(14.dp), horizontalAlignment = Alignment.CenterHorizontally) {
            Text(c.applicationInfo.loadLabel(c.packageManager).toString(), fontSize = 28.sp, fontWeight = FontWeight.Bold); Text("Version $v", color = Dim)
            Spacer(Modifier.height(10.dp))
            Text(t("Free software under the GNU General Public License, version 3 or later. It comes without any warranty.", "Freie Software unter der GNU General Public License, Version 3 oder neuer. Ohne jede Gewährleistung."), color = Dim, textAlign = TextAlign.Center, fontSize = 14.sp)
        }
        Group {
            if (remember { asset(c, "imprint_en.txt").isNotEmpty() }) RowItem(t("Legal notice and contact", "Impressum und Kontakt")) { go("text:" + t("imprint_en.txt", "imprint_de.txt")) }
            RowItem(t("Privacy", "Datenschutz")) { go("text:" + t("privacy_en.txt", "privacy_de.txt")) }
            RowItem(t("Notes on use and trademarks", "Hinweise zu Nutzung und Marken")) { go("text:" + t("notice_en.txt", "notice_de.txt")) }
            RowItem(t("Source code", "Quellcode")) { go("text:" + t("source_en.txt", "source_de.txt")) }
        }
        Group(t("Licences", "Lizenzen")) {
            RowItem(t("Components used", "Verwendete Bestandteile")) { go("text:components.txt") }
            for (f in remember { c.assets.list("licenses")?.toList() ?: emptyList() }) RowItem(f.removeSuffix(".txt")) { go("text:licenses/$f") }
        }
    }
}
@Composable private fun TextPage(name: String, back: () -> Unit) {
    val c = LocalContext.current
    val txt = remember(name) { asset(c, name) }
    Page(if (name.startsWith("imprint")) t("Legal notice", "Impressum") else name.substringAfterLast('/').removeSuffix(".txt").replace("_en", "").replace("_de", "").replaceFirstChar { it.uppercase() }, back) {
        for (p in remember(txt) { txt.split("\n\n") }) Text(p, fontSize = 13.sp, lineHeight = 18.sp, modifier = Modifier.padding(4.dp, 5.dp), fontFamily = if (name.startsWith("licenses")) FontFamily.Monospace else FontFamily.Default)
    }
}
