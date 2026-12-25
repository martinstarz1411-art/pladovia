// Pladovia. SPDX-License-Identifier: GPL-3.0-or-later
package app.pladovia.core

import android.content.Intent
import android.graphics.BitmapFactory
import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.FilterQuality
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File

object Lib {
    var games by mutableStateOf<List<Game>>(emptyList())
    var scanning by mutableStateOf(false)
    var rev by mutableIntStateOf(0)
    suspend fun refresh(c: android.content.Context) { scanning = true; games = withContext(Dispatchers.IO) { Library.scan(c) }; scanning = false; rev++ }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable fun LibraryScreen(play: (Game, Boolean) -> Unit, nav: (String) -> Unit, toast: (String) -> Unit) {
    val c = LocalContext.current
    val scope = rememberCoroutineScope()
    var query by remember { mutableStateOf("") }
    var searching by remember { mutableStateOf(false) }
    var sys by remember { mutableStateOf<Sys?>(null) }
    var sheet by remember { mutableStateOf<Game?>(null) }
    var choose by remember { mutableStateOf<List<Game>?>(null) }
    var favs by remember { mutableStateOf(false) }
    var adding by remember { mutableStateOf(false) }
    val folder = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocumentTree()) { u ->
        if (u != null) { c.contentResolver.takePersistableUriPermission(u, Intent.FLAG_GRANT_READ_URI_PERMISSION); Cfg.setList("folders", (Cfg.list("folders") + u.toString()).distinct()); scope.launch { Lib.refresh(c) } }
    }
    val files = rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { l ->
        if (l.isNotEmpty()) scope.launch { Lib.scanning = true; val n = withContext(Dispatchers.IO) { Library.import(c, l) }; Lib.refresh(c)
            toast(if (n == 0) t("No supported game file selected", "Keine unterstützte Spieldatei ausgewählt") else t("$n added", "$n hinzugefügt")) }
    }
    LaunchedEffect(Unit) { if (Lib.games.isEmpty()) Lib.refresh(c) }
    val games = Lib.games.filter { (sys == null || it.sys == sys) && (!favs || isFav(it)) && (query.isBlank() || it.title.contains(query.trim(), true) || it.name.contains(query.trim(), true)) }.let { l ->
        if (Cfg.str("sort", "name") == "recent") l.sortedByDescending { Cfg.game(it.stem).optLong("last") } else if (Cfg.str("sort", "name") == "system") l.sortedBy { it.sys } else l }.sortedByDescending { isFav(it) }
    // versions of a game (languages, revisions) share a tile that shows the one played last; favourites stay on their own
    val tiles = if (favs) games.map { listOf(it) } else games.groupBy { it.version.key }.values.toList()
    val last = Lib.games.maxByOrNull { Cfg.game(it.stem).optLong("last") }?.takeIf { Cfg.game(it.stem).optLong("last") > 0 }

    Box(Modifier.fillMaxSize().background(Night)) {
        Box(Modifier.fillMaxWidth().height(260.dp).background(Brush.verticalGradient(listOf(Color(0xFF241F4A), Night))))
        LazyVerticalGrid(GridCells.Adaptive(150.dp), Modifier.fillMaxSize().windowInsetsPadding(WindowInsets.safeDrawing.only(WindowInsetsSides.Horizontal)),
            contentPadding = PaddingValues(16.dp, WindowInsets.safeDrawing.asPaddingValues().calculateTopPadding() + 8.dp, 16.dp, 110.dp),
            horizontalArrangement = Arrangement.spacedBy(14.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
            item(span = { GridItemSpan(maxLineSpan) }) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    if (searching) OutlinedTextField(query, { query = it }, Modifier.weight(1f), placeholder = { Text(t("Search", "Suchen")) }, singleLine = true, shape = RoundedCornerShape(16.dp),
                        leadingIcon = { Icon(Icons.Rounded.Search, null) })
                    else Text(c.applicationInfo.loadLabel(c.packageManager).toString(), Modifier.weight(1f), fontSize = 27.sp, fontWeight = FontWeight.Bold)
                    IconButton({ searching = !searching; if (!searching) query = "" }) { Icon(if (searching) Icons.Rounded.Close else Icons.Rounded.Search, t("Search", "Suchen")) }
                    IconButton({ nav("settings") }) { Icon(Icons.Rounded.Settings, t("Settings", "Einstellungen")) }
                }
            }
            if (last != null && !searching) item(span = { GridItemSpan(maxLineSpan) }) { Continue(last, { play(last, true) }) { sheet = last } }
            Hooks.addOn?.let { a -> item(span = { GridItemSpan(maxLineSpan) }) { Column { a.LibraryTop(nav) } } }
            if (Lib.games.isNotEmpty()) item(span = { GridItemSpan(maxLineSpan) }) {
                Row(Modifier.horizontalScroll(rememberScrollState()), Arrangement.spacedBy(8.dp), Alignment.CenterVertically) {
                    Pill(t("All", "Alle"), sys == null && !favs) { sys = null; favs = false }
                    if (favs || Lib.games.any { isFav(it) }) Pill(t("Favourites", "Favoriten"), favs, Icons.Rounded.Favorite) { favs = !favs }
                    for (s in Sys.entries) if (Lib.games.any { it.sys == s }) Pill(s.id, sys == s) { sys = if (sys == s) null else s }
                    val so = Cfg.str("sort", "name")
                    Pill(when (so) { "recent" -> t("Recent", "Zuletzt"); "system" -> "System"; else -> "A–Z" }, false, Icons.Rounded.SwapVert) { Cfg.set("sort", when (so) { "name" -> "recent"; "recent" -> "system"; else -> "name" }) }
                }
            }
            items(tiles, key = { it.first().name }) { l -> Tile(shown(l), l.size) { if (l.size > 1) choose = Lib.games.filter { it in l } else sheet = l.first() } }
            if (Lib.games.isEmpty() && !Lib.scanning) item(span = { GridItemSpan(maxLineSpan) }) {
                Column(Modifier.fillMaxWidth().padding(20.dp, 70.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                    Box(Modifier.size(92.dp).background(Glow, RoundedCornerShape(28.dp)), Alignment.Center) { Icon(Icons.Rounded.SportsEsports, null, Modifier.size(52.dp), tint = Night) }
                    Spacer(Modifier.height(22.dp))
                    Text(t("Your library is empty", "Deine Bibliothek ist leer"), fontSize = 21.sp, fontWeight = FontWeight.SemiBold)
                    Text(t("Add game files that you own (${Sys.types}). This app contains no games.",
                        "Füge Spieldateien hinzu, die dir gehören (${Sys.types}). Diese App enthält keine Spiele."), color = Dim, textAlign = TextAlign.Center, modifier = Modifier.padding(0.dp, 8.dp, 0.dp, 24.dp))
                    BigButton(t("Choose folder", "Ordner auswählen"), Icons.Rounded.FolderOpen, Modifier.widthIn(max = 320.dp).fillMaxWidth()) { folder.launch(null) }
                    Spacer(Modifier.height(10.dp))
                    BigButton(t("Copy single files", "Einzelne Dateien kopieren"), Icons.Rounded.FileOpen, Modifier.widthIn(max = 320.dp).fillMaxWidth(), false) { files.launch(arrayOf("*/*")) }
                }
            }
        }
        if (Lib.scanning) LinearProgressIndicator(Modifier.fillMaxWidth().windowInsetsPadding(WindowInsets.statusBars))
        if (Lib.games.isNotEmpty()) FloatingActionButton({ adding = true }, Modifier.align(Alignment.BottomEnd).windowInsetsPadding(WindowInsets.safeDrawing).padding(20.dp), containerColor = Violet, contentColor = Night) { Icon(Icons.Rounded.Add, t("Add games", "Spiele hinzufügen")) }
    }
    if (adding) Pick(t("Add games", "Spiele hinzufügen"), listOf(0 to t("Choose a folder (files stay where they are)", "Ordner auswählen (Dateien bleiben, wo sie sind)"), 1 to t("Copy files into the app", "Dateien in die App kopieren"),
        2 to t("Search again", "Neu einlesen")), null, { adding = false }) { adding = false; when (it) { 0 -> folder.launch(null); 1 -> files.launch(arrayOf("*/*")); else -> scope.launch { Lib.refresh(c) } } }
    choose?.let { l -> Pick(l.first().version.group + " – " + t("Choose a version", "Fassung wählen"), l.map { g -> g to versionLabel(g, l) }, shown(l), { choose = null }) { choose = null; sheet = it } }
    sheet?.let { g -> ModalBottomSheet({ sheet = null }, sheetState = rememberModalBottomSheetState(true), containerColor = Panel) { GameSheet(g, { r -> sheet = null; play(g, r) }, { sheet = null; nav(it) }, toast) { sheet = null; scope.launch { Lib.refresh(c) } } } }
}

@Composable private fun Continue(g: Game, go: () -> Unit, more: () -> Unit) {
    val f = Session.stateFile(g.stem, "auto")
    val img = loadImage(g.name, Lib.rev, f.lastModified()) { BitmapFactory.decodeFile(f.path + ".png") } ?: loadImage(g.name, "c") { Library.cover(Hooks0.ctx, g) }
    Row(Modifier.fillMaxWidth().tap(RoundedCornerShape(22.dp), onClick = go).background(Panel).padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
        Box(Modifier.size(104.dp, 84.dp).clip(RoundedCornerShape(14.dp)).background(Night), Alignment.Center) { if (img != null) Image(img.asImageBitmap(), null, Modifier.fillMaxSize(), contentScale = ContentScale.Crop, filterQuality = FilterQuality.Low) }
        Column(Modifier.weight(1f).padding(14.dp, 0.dp)) {
            Text(if (f.exists()) t("CONTINUE", "FORTSETZEN") else t("LAST PLAYED", "ZULETZT GESPIELT"), color = Teal, fontSize = 11.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.sp)
            Text(g.title, fontSize = 18.sp, fontWeight = FontWeight.SemiBold, maxLines = 2, overflow = TextOverflow.Ellipsis)
            Text(fmtPlay(Cfg.game(g.stem).optLong("playtime")), color = Dim, fontSize = 13.sp)
        }
        Box(Modifier.size(46.dp).background(Glow, RoundedCornerShape(50)), Alignment.Center) { Icon(Icons.Rounded.PlayArrow, t("Play", "Spielen"), tint = Night) }
        IconButton(more) { Icon(Icons.Rounded.MoreVert, t("More", "Mehr"), tint = Dim) }
    }
}
private fun shown(l: List<Game>) = l.maxByOrNull { Cfg.game(it.stem).optLong("last") }!!
private fun versionLabel(g: Game, l: List<Game>) = g.version.name.let { n -> if (n.isNotEmpty() && l.count { it.version.name == n } == 1) n else if (n.isEmpty()) g.stem else "$n · ${g.stem}" }
private fun isFav(g: Game) = Cfg.game(g.stem).optBoolean("favorite")
object Hooks0 { lateinit var ctx: android.content.Context }

@Composable fun Cover(g: Game, modifier: Modifier) {
    val img = loadImage(g.name, Lib.rev) { Library.cover(Hooks0.ctx, g) }
    val shot = if (img == null) loadImage(g.name, Lib.rev, 1) { BitmapFactory.decodeFile(Session.stateFile(g.stem, "auto").path + ".png") } else null
    Box(modifier.background(Brush.linearGradient(g.sys.colors.map { Color(it) })), Alignment.Center) {
        val small = img != null && img.width <= 48
        if (img != null) Image(img.asImageBitmap(), null, if (small) Modifier.fillMaxSize(.5f) else Modifier.fillMaxSize(), contentScale = if (small) ContentScale.Fit else ContentScale.Crop, filterQuality = if (small) FilterQuality.None else FilterQuality.Medium)
        else if (shot != null) Image(shot.asImageBitmap(), null, Modifier.fillMaxSize(), contentScale = ContentScale.Crop, filterQuality = FilterQuality.None)
        else Text(g.title.split(' ', '-').filter { it.isNotBlank() && it[0].isLetterOrDigit() }.take(2).joinToString("") { it.take(1).uppercase() }, fontSize = 42.sp, fontWeight = FontWeight.Bold, color = Color.White.copy(alpha = .75f))
    }
}
@Composable private fun Tile(g: Game, versions: Int, onClick: () -> Unit) = Column(Modifier.tap(RoundedCornerShape(18.dp), onClick = onClick).background(Panel)) {
    Box { Cover(g, Modifier.fillMaxWidth().aspectRatio(1.05f))
        Text(g.sys.id, Modifier.padding(8.dp).background(Color(0xB0101218), RoundedCornerShape(8.dp)).padding(7.dp, 2.dp), fontSize = 11.sp, fontWeight = FontWeight.Bold)
        if (isFav(g)) Icon(Icons.Rounded.Favorite, t("Favourite", "Favorit"), Modifier.align(Alignment.TopEnd).padding(8.dp).background(Color(0xB0101218), RoundedCornerShape(8.dp)).padding(5.dp).size(15.dp), tint = Rose) }
    Column(Modifier.padding(11.dp, 9.dp)) {
        Text(if (versions > 1) g.version.group else g.title, fontSize = 14.sp, fontWeight = FontWeight.Medium, maxLines = 2, minLines = 2, overflow = TextOverflow.Ellipsis, lineHeight = 18.sp)
        Text(if (versions > 1) t("$versions versions", "$versions Fassungen") else fmtPlay(Cfg.game(g.stem).optLong("playtime")), color = Dim, fontSize = 12.sp)
    }
}

@Composable private fun GameSheet(g: Game, play: (Boolean) -> Unit, nav: (String) -> Unit, toast: (String) -> Unit, refresh: () -> Unit) {
    val c = LocalContext.current
    var ask by remember { mutableStateOf("") }
    val auto = Session.stateFile(g.stem, "auto")
    val save = File(Dirs.saves, g.stem + ".srm")
    var pending by remember { mutableStateOf<Uri?>(null) }
    val pickCover = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { u -> if (u != null) { runCatching {
        val b = c.contentResolver.openInputStream(u)!!.use { BitmapFactory.decodeStream(it) }!!
        val k = 640f / maxOf(b.width, b.height, 640)
        val o = java.io.ByteArrayOutputStream(); android.graphics.Bitmap.createScaledBitmap(b, (b.width * k).toInt(), (b.height * k).toInt(), true).compress(android.graphics.Bitmap.CompressFormat.PNG, 100, o)
        writeAtomic(Library.coverFile(g), o.toByteArray()); Library.forgetCover(g); refresh() }.onFailure { toast(t("Picture could not be read", "Bild nicht lesbar")) } } }
    val exp = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/octet-stream")) { u -> if (u != null) toast(if (runCatching { c.contentResolver.openOutputStream(u, "wt")!!.use { it.write(save.readBytes()) } }.isSuccess) t("Save exported", "Spielstand exportiert") else t("Export failed", "Export fehlgeschlagen")) }
    val imp = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { u -> pending = u }
    Column(Modifier.verticalScroll(rememberScrollState()).padding(20.dp, 0.dp, 20.dp, 28.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Cover(g, Modifier.size(92.dp).clip(RoundedCornerShape(18.dp)))
            Column(Modifier.weight(1f).padding(start = 16.dp)) {
                Text(g.title, fontSize = 20.sp, fontWeight = FontWeight.SemiBold)
                Text("${g.sys.id} · ${fmtSize(g.size)} · ${fmtPlay(Cfg.game(g.stem).optLong("playtime"))}", color = Dim, fontSize = 13.sp)
                val l = Cfg.game(g.stem).optLong("last"); if (l > 0) Text(t("Last played ", "Zuletzt gespielt ") + Session.fmtDate(l), color = Dim, fontSize = 13.sp)
            }
            val fav = isFav(g)
            IconButton({ Cfg.setGame(g.stem, "favorite", if (fav) null else true) }) { Icon(if (fav) Icons.Rounded.Favorite else Icons.Rounded.FavoriteBorder, if (fav) t("Remove from favourites", "Aus Favoriten entfernen") else t("Add to favourites", "Zu Favoriten"), tint = if (fav) Rose else Dim) }
        }
        Spacer(Modifier.height(18.dp))
        if (auto.exists()) { BigButton(t("Continue", "Fortsetzen") + " (" + Session.fmtDate(auto.lastModified()) + ")", Icons.Rounded.PlayArrow, Modifier.fillMaxWidth()) { play(true) }; Spacer(Modifier.height(10.dp)) }
        BigButton(if (auto.exists()) t("Restart (loads your normal save)", "Neu starten (lädt normalen Spielstand)") else t("Play", "Spielen"), if (auto.exists()) Icons.Rounded.RestartAlt else Icons.Rounded.PlayArrow, Modifier.fillMaxWidth(), !auto.exists()) { play(false) }
        Hooks.addOn?.GameActions(g, nav, refresh)
        Group {
            RowItem(t("Choose cover picture", "Titelbild wählen"), icon = Icons.Rounded.Image) { pickCover.launch(arrayOf("image/*")) }
            if (Library.coverFile(g).exists()) RowItem(t("Remove cover picture", "Titelbild entfernen"), icon = Icons.Rounded.HideImage) { Library.coverFile(g).delete(); Library.forgetCover(g); refresh() }
            RowItem(t("Export save file", "Spielstand exportieren"), icon = Icons.Rounded.Upload, enabled = save.exists()) { exp.launch(g.stem + ".srm") }
            RowItem(t("Import save file", "Spielstand importieren"), t("The current save is backed up first", "Der bisherige Stand wird vorher gesichert"), Icons.Rounded.Download) { imp.launch(arrayOf("*/*")) }
            if (g.file != null && g.file.parentFile == Dirs.games) RowItem(t("Remove game from the app", "Spiel aus der App entfernen"), t("Saves are kept", "Spielstände bleiben erhalten"), Icons.Rounded.Delete, color = Rose) { ask = "del" }
        }
    }
    if (ask == "del") Ask(t("Remove game?", "Spiel entfernen?"), t("The copied file ${g.name} will be deleted from the app. Your saves stay.", "Die kopierte Datei ${g.name} wird aus der App gelöscht. Deine Spielstände bleiben."), t("Remove", "Entfernen"), true, { ask = "" }) { g.file?.delete(); refresh() }
    pending?.let { u -> Ask(t("Replace save?", "Spielstand ersetzen?"), t("The selected file replaces the save of this game. The automatic save state is removed so that the new save is used.", "Die gewählte Datei ersetzt den Spielstand dieses Spiels. Der automatische Zwischenstand wird entfernt, damit der neue Stand gilt."), t("Replace", "Ersetzen"), true, { pending = null }) {
        toast(if (runCatching {
                val d = c.contentResolver.openInputStream(u)!!.use { it.readBytes() }
                check(d.size in 128..(8 shl 20))
                if (save.exists()) save.copyTo(File(Dirs.backups, g.stem + "_" + java.text.SimpleDateFormat("yyyyMMdd_HHmmss", java.util.Locale.US).format(java.util.Date()) + ".srm"), true)
                writeAtomic(save, d)
                if (auto.exists()) auto.renameTo(File(auto.path + ".bak"))
            }.isSuccess) t("Save imported", "Spielstand importiert") else t("This is not a save file", "Das ist keine Spielstand-Datei")); refresh() } }
}
