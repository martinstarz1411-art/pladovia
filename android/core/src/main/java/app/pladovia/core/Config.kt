// Pladovia. SPDX-License-Identifier: GPL-3.0-or-later
package app.pladovia.core

import android.content.Context
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.util.Locale

/** English / German text, switches live with the language setting. */
fun t(en: String, de: String): String = if (Cfg.german) de else en

fun writeAtomic(f: File, data: ByteArray) {
    f.parentFile?.mkdirs()
    val tmp = File(f.path + ".tmp")
    java.io.FileOutputStream(tmp).use { it.write(data); it.flush(); it.fd.sync() }
    if (!tmp.renameTo(f)) { f.delete(); check(tmp.renameTo(f)) { "rename ${f.name}" } }
}

object Dirs {
    lateinit var root: File
    private fun d(n: String) = File(root, n).apply { mkdirs() }
    val games get() = d("ROMs"); val saves get() = d("saves"); val states get() = d("states")
    val screenshots get() = d("screenshots"); val system get() = d("system"); val covers get() = d("covers")
    val cheats get() = d("cheats"); val backups get() = File(saves, backupFolder).apply { mkdirs() }
    var backupFolder = "backups"
}

val FF_STEPS = listOf(2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 16, 20, 0)
const val SLOTS = 10

enum class Btn(val bit: Int) {     // libretro joypad ids
    B(0), Y(1), SELECT(2), START(3), UP(4), DOWN(5), LEFT(6), RIGHT(7), A(8), X(9), L(10), R(11);
    val label get() = when (this) {
        UP -> t("D-pad up", "Steuerkreuz hoch"); DOWN -> t("D-pad down", "Steuerkreuz runter")
        LEFT -> t("D-pad left", "Steuerkreuz links"); RIGHT -> t("D-pad right", "Steuerkreuz rechts")
        SELECT -> "Select"; START -> "Start"; else -> name
    }
}

enum class Hot(val hold: Boolean, val en: String, val de: String) {
    MENU(false, "Open menu", "Menü öffnen"),
    FF_HOLD(true, "Fast-forward (hold)", "Vorspulen (halten)"),
    FF_TOGGLE(false, "Fast-forward on/off", "Vorspulen an/aus"),
    FF_FASTER(false, "Speed up", "Tempo schneller"),
    FF_SLOWER(false, "Speed down", "Tempo langsamer"),
    REWIND(true, "Rewind (hold)", "Zurückspulen (halten)"),
    QSAVE(false, "Quick save", "Schnellspeichern"),
    QLOAD(false, "Quick load", "Schnellladen"),
    SLOT_PREV(false, "Previous slot", "Slot zurück"),
    SLOT_NEXT(false, "Next slot", "Slot vor"),
    SCREENSHOT(false, "Screenshot", "Screenshot"),
    FULLSCREEN(false, "Show/hide touch buttons", "Touch-Tasten ein/aus"),
    PAUSE(false, "Pause", "Pause"),
    FRAME_ADVANCE(false, "Single frame (paused)", "Einzelbild (in Pause)"),
    LAYOUT(false, "Dual screen: layout", "Zwei Bildschirme: Layout"),
    SWAP(false, "Dual screen: swap", "Zwei Bildschirme: tauschen"),
    MIC(true, "Dual screen: blow into microphone", "Zwei Bildschirme: ins Mikrofon pusten"),
    TURBO_A(true, "Turbo A (hold)", "Turbo-A (halten)"),
    TURBO_B(true, "Turbo B (hold)", "Turbo-B (halten)"),
    SLOWMO(true, "Slow motion (hold)", "Zeitlupe (halten)");
    val label get() = t(en, de)
}

val DEFAULT_PAD: Map<String, List<String>> = mapOf(
    "UP" to listOf("dpup", "lefty-"), "DOWN" to listOf("dpdown", "lefty+"), "LEFT" to listOf("dpleft", "leftx-"), "RIGHT" to listOf("dpright", "leftx+"),
    "A" to listOf("a"), "B" to listOf("b"), "X" to listOf("y"), "Y" to listOf("x"), "L" to listOf("leftshoulder"), "R" to listOf("rightshoulder"),
    "START" to listOf("start"), "SELECT" to listOf("back"), "MENU" to listOf("guide"),
    "REWIND" to listOf("triggerleft"), "FF_HOLD" to listOf("triggerright"), "QSAVE" to listOf("rightstick"), "QLOAD" to listOf("leftstick"))
val DEFAULT_KEYS: Map<String, List<String>> = mapOf(
    "UP" to listOf("W", "DPAD_UP"), "DOWN" to listOf("S", "DPAD_DOWN"), "LEFT" to listOf("A", "DPAD_LEFT"), "RIGHT" to listOf("D", "DPAD_RIGHT"),
    "A" to listOf("ENTER"), "B" to listOf("DEL"), "X" to listOf("SPACE"), "Y" to listOf("J"), "L" to listOf("Q"), "R" to listOf("E"),
    "START" to listOf("K"), "SELECT" to listOf("SHIFT_LEFT", "SHIFT_RIGHT"), "MENU" to listOf("ESCAPE", "F1"), "FF_HOLD" to listOf("TAB"),
    "FF_TOGGLE" to listOf("F"), "FF_FASTER" to listOf("PLUS", "PAGE_UP"), "FF_SLOWER" to listOf("MINUS", "PAGE_DOWN"), "REWIND" to listOf("R"),
    "QSAVE" to listOf("F5"), "QLOAD" to listOf("F8"), "SLOT_PREV" to listOf("F6"), "SLOT_NEXT" to listOf("F7"), "SCREENSHOT" to listOf("F12"),
    "FULLSCREEN" to listOf("F11"), "PAUSE" to listOf("P"), "FRAME_ADVANCE" to listOf("O"), "LAYOUT" to listOf("F3"), "SWAP" to listOf("F4"),
    "MIC" to listOf("M"), "TURBO_A" to listOf("C"), "TURBO_B" to listOf("V"), "SLOWMO" to listOf("T"))
val ACTIONS: List<String> = Btn.entries.map { it.name } + Hot.entries.map { it.name }

/** All settings: one JSON file, readable from every thread, changes repaint the screen. */
object Cfg {
    private lateinit var file: File
    private var o = JSONObject()
    private var rev by mutableIntStateOf(0)
    private var langState by mutableStateOf("auto")
    val german: Boolean get() = when (langState) { "de" -> true; "en" -> false; else -> Locale.getDefault().language == "de" }

    fun init(c: Context) {
        if (::file.isInitialized) return
        Dirs.root = c.getExternalFilesDir(null) ?: c.filesDir
        file = File(c.filesDir, "settings.json")
        o = runCatching { JSONObject(file.readText()) }.getOrElse { JSONObject() }
        langState = str("language", "auto")
    }

    @Synchronized private fun raw(k: String): Any? = o.opt(k)
    fun str(k: String, d: String): String { rev; return raw(k) as? String ?: d }
    fun int(k: String, d: Int): Int { rev; return (raw(k) as? Number)?.toInt() ?: d }
    fun float(k: String, d: Float): Float { rev; return (raw(k) as? Number)?.toFloat() ?: d }
    fun bool(k: String, d: Boolean): Boolean { rev; return raw(k) as? Boolean ?: d }

    fun setObj(k: String, v: JSONObject?) = set(k, v)
    fun setList(k: String, v: List<String>) = set(k, JSONArray(v))
    fun set(k: String, v: Any?) {
        synchronized(this) { if (v == null) o.remove(k) else o.put(k, v) }
        if (k == "language") langState = v as? String ?: "auto"
        changed()
    }
    private fun changed() { rev++; save() }
    private val saver = java.util.concurrent.Executors.newSingleThreadScheduledExecutor { Thread(it, "lume-cfg") }
    private val waiting = java.util.concurrent.atomic.AtomicBoolean()
    private fun save() { if (!waiting.getAndSet(true)) saver.schedule({ write() }, 400, java.util.concurrent.TimeUnit.MILLISECONDS) }
    private fun write() {
        waiting.set(false)
        val s = synchronized(this) { o.toString(1) }
        runCatching { synchronized(file) { writeAtomic(file, s.toByteArray()) } }
    }
    /** Write open changes at once (app goes to the background). */
    fun flush() { if (waiting.get()) write() }

    // ---- per game
    @Synchronized private fun games() = o.optJSONObject("games") ?: JSONObject().also { o.put("games", it) }
    fun game(stem: String): JSONObject { rev; return synchronized(this) { JSONObject((games().optJSONObject(stem) ?: JSONObject()).toString()) } }
    fun setGame(stem: String, k: String, v: Any?) {
        synchronized(this) {
            val g = games().optJSONObject(stem) ?: JSONObject().also { games().put(stem, it) }
            if (v == null) g.remove(k) else g.put(k, v)
        }
        changed()
    }
    fun slot(stem: String) = game(stem).optInt("slot", 1).coerceIn(1, SLOTS)

    // ---- core options
    fun coreOptions(core: String): Map<String, String> { rev; return synchronized(this) {
        val c = o.optJSONObject("core_options")?.optJSONObject(core) ?: JSONObject()
        c.keys().asSequence().associateWith { c.getString(it) }
    } }
    fun setCoreOption(core: String, k: String, v: String?) {
        synchronized(this) {
            val all = o.optJSONObject("core_options") ?: JSONObject().also { o.put("core_options", it) }
            val c = all.optJSONObject(core) ?: JSONObject().also { all.put(core, it) }
            if (v == null) c.remove(k) else c.put(k, v)
        }
        changed()
    }
    fun clearCoreOptions(core: String) { synchronized(this) { o.optJSONObject("core_options")?.remove(core) }; changed() }

    // ---- controls: profile -> pad/keys -> action -> [inputs]
    private const val STD = "Standard"
    val profile: String get() = str("profile", STD)
    @Synchronized private fun profs() = o.optJSONObject("profiles") ?: JSONObject().also { it.put(STD, JSONObject()); o.put("profiles", it) }
    fun profiles(): List<String> { rev; return synchronized(this) { profs().keys().asSequence().toList() } }
    fun binding(kind: String, action: String): List<String> { rev; return synchronized(this) {
        val a = profs().optJSONObject(profile)?.optJSONObject(kind)?.optJSONArray(action)
        if (a != null) List(a.length()) { a.getString(it) } else (if (kind == "pad") DEFAULT_PAD else DEFAULT_KEYS)[action] ?: emptyList()
    } }
    fun bind(kind: String, action: String, inputs: List<String>) {
        synchronized(this) {
            val p = profs().optJSONObject(profile) ?: JSONObject().also { profs().put(profile, it) }
            val k = p.optJSONObject(kind) ?: JSONObject().also { p.put(kind, it) }
            k.put(action, JSONArray(inputs))
        }
        changed()
    }
    /** Give the input to this action only. */
    fun bindExclusive(kind: String, action: String, input: String, add: Boolean) {
        for (a in ACTIONS) if (a != action && input in binding(kind, a)) bind(kind, a, binding(kind, a) - input)
        bind(kind, action, if (add) (binding(kind, action) + input).distinct() else listOf(input))
    }
    fun addProfile(name: String) { synchronized(this) { profs().put(name, JSONObject((profs().optJSONObject(profile) ?: JSONObject()).toString())) }; set("profile", name) }
    fun renameProfile(name: String) { val old = profile; if (name == old || name in profiles()) return; addProfile(name); synchronized(this) { profs().remove(old) }; changed() }
    fun deleteProfile() { if (profiles().size < 2) return; synchronized(this) { profs().remove(profile) }; set("profile", profiles().first()) }
    fun resetProfile() { synchronized(this) { profs().put(profile, JSONObject()) }; changed() }
    fun revision() = rev

    // ---- free JSON (touch layout, controller set-up, folders)
    fun obj(k: String): JSONObject { rev; return synchronized(this) { JSONObject((o.optJSONObject(k) ?: JSONObject()).toString()) } }
    fun list(k: String): List<String> { rev; return synchronized(this) { val a = o.optJSONArray(k) ?: JSONArray(); List(a.length()) { a.getString(it) } } }

    // ---- frequently used
    val filter get() = str("filter", "sharp")
    val volume get() = float("volume", 0.8f)
    val ffSpeed get() = int("ff_speed", 4)
}
