// Pladovia. SPDX-License-Identifier: GPL-3.0-or-later
package app.pladovia.core

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.RectF
import android.os.Process
import android.util.Log
import android.view.Surface
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.concurrent.ConcurrentLinkedQueue
import java.util.concurrent.CountDownLatch
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.util.zip.Deflater
import java.util.zip.Inflater
import kotlin.math.abs
import kotlin.math.floor
import kotlin.math.max
import kotlin.math.min

data class Cheat(val name: String, val code: String, val on: Boolean)

/** One running game with its own emulation thread. */
class Session(private val ctx: Context, val game: Game, private val resume: Boolean) {
    companion object {
        const val TAG = "Pladovia"
        private val MAGICS = listOf("RLUME1", "PKEMU1")       // file format shared with the desktop version; second: earlier versions
        /** First bytes of new save states. */
        var stateMagic = MAGICS[0]
        val LAYOUTS = listOf("top-bottom", "bottom-top", "left-right", "right-left", "top", "bottom", "largescreen-top", "largescreen-bottom")
        fun layoutName(v: String) = when (v) {
            "top-bottom" -> t("Stacked", "Übereinander"); "bottom-top" -> t("Stacked, swapped", "Übereinander, getauscht")
            "left-right" -> t("Side by side", "Nebeneinander"); "right-left" -> t("Side by side, swapped", "Nebeneinander, getauscht")
            "top" -> t("Upper screen only", "Nur oberer Bildschirm"); "bottom" -> t("Lower screen only", "Nur unterer Bildschirm")
            "largescreen-top" -> t("Upper screen large", "Oberer groß"); else -> t("Lower screen large", "Unterer groß")
        }
        fun stateFile(stem: String, slot: String) = File(Dirs.states, "$stem.$slot.state")
        fun slotName(n: Int) = "slot$n"
        fun stateTime(f: File): Long = if (!f.exists()) 0 else runCatching {
            f.inputStream().use { i ->
                val h = ByteArray(10); i.read(h)
                val n = (h[6].toInt() and 255) or (h[7].toInt() and 255 shl 8)
                val m = ByteArray(n); i.read(m)
                (JSONObject(String(m)).getDouble("time") * 1000).toLong()
            }
        }.getOrDefault(f.lastModified())
        fun fmtDate(ms: Long): String = SimpleDateFormat(t("MMM d, HH:mm", "dd.MM. HH:mm"), if (Cfg.german) Locale.GERMAN else Locale.ENGLISH).format(Date(ms))
        private val io = Executors.newSingleThreadExecutor { Thread(it, "lume-io") }
        /** Wait until all writes are on the disk. */
        fun settle() { val l = CountDownLatch(1); io.execute { l.countDown() }; l.await(20, TimeUnit.SECONDS) }
        @Volatile var active: Session? = null
    }

    // ---- shown on screen
    var ready by mutableStateOf(false); private set
    var error by mutableStateOf<String?>(null); private set
    var progress by mutableStateOf("")
    var paused by mutableStateOf(false); private set
    var fast by mutableStateOf(false); private set
    var note by mutableStateOf(""); private set
    var noteSerial by mutableIntStateOf(0); private set
    var info by mutableStateOf(""); private set
    var statesRev by mutableIntStateOf(0); private set
    var menuRev by mutableLongStateOf(0)
    var frameW = 0; private set
    var frameH = 0; private set
    var coreId = ""; private set
    var coreTitle = ""; private set
    var ended = false; private set
    /** file that is really running (an add-on may have prepared a copy) */
    var loadedPath: String? = null; private set
    var onEnd: (() -> Unit)? = null

    // ---- input, written by the user interface
    @Volatile var touchJoy = 0
    /** buttons touched since the last look: very short taps are never lost */
    private val latch = java.util.concurrent.atomic.AtomicInteger()
    fun press(j: Int) { touchJoy = j; latch.accumulateAndGet(j) { a, b -> a or b } }
    /** Very short presses last at least three pictures, games with 30 pictures per second read the buttons less often. */
    private var recent = 0; private var recentLeft = 0
    fun buttons(): Int {
        val n = latch.getAndSet(0)
        if (n != 0) { recent = n; recentLeft = 3 }
        return touchJoy or padJoy or (if (recentLeft-- > 0) recent else 0)
    }
    fun pad(j: Int) { padJoy = j; latch.accumulateAndGet(j) { a, b -> a or b } }
    @Volatile var padJoy = 0
    @Volatile var touchHold = 0
    @Volatile var padHold = 0
    @Volatile var ptrX = 0f; @Volatile var ptrY = 0f; @Volatile var ptrDown = false
    /** Very short taps on the touch screen last at least three pictures, too. */
    @Volatile private var penTap = false; private var penLeft = 0
    fun pen(down: Boolean) { ptrDown = down; if (down) penTap = true }
    private fun penDown(): Boolean { if (penTap) { penTap = false; penLeft = 3 }; return penLeft-- > 0 || ptrDown }
    @Volatile var menuOpen = false
    @Volatile var visible = true
    /** an add-on shows something of its own: the game waits */
    @Volatile var blocked = false
    @Volatile var keepSound = false
    @Volatile var displayHz = 60f

    // ---- picture area
    @Volatile private var viewW = 0
    @Volatile private var viewH = 0
    @Volatile private var area = RectF()
    @Volatile private var landscape = false
    private val quads = FloatArray(72)
    private var nQuads = 0
    /** where the lower (touch) screen is, in view pixels */
    @Volatile var touchRect: RectF? = null; private set

    private val cmds = ConcurrentLinkedQueue<() -> Unit>()
    private val lock = Object()
    @Volatile private var quit = false
    @Volatile private var hasWindow = false
    /** Preparing and loading can take many seconds; until then nothing waits for this thread (the interface would freeze). */
    @Volatile var booting = true; private set
    private var pendingWindow: Surface? = null          // guarded by lock
    private var dirtyPicture = true
    private var fps = 60.0
    private val stat = DoubleArray(9)
    private var frames = 0L
    private var sramHash = 0L
    private var lastSramCheck = 0L
    private var backedUp = false
    private var playNs = 0L
    private var rewindOk = false
    private val pix = IntArray(512 * 512)
    val cheats = mutableListOf<Cheat>()
    private val sramFile = File(Dirs.saves, game.stem + ".srm")
    private val rtcFile = File(Dirs.saves, game.stem + ".rtc")
    private val thread = Thread({ main() }, "lume-emu")

    fun start() { active = this; thread.start() }
    fun post(f: () -> Unit) { cmds.add(f); synchronized(lock) { lock.notifyAll() } }
    /** Run on the emulation thread and wait for it; null while the game is still being prepared. */
    fun <T> call(f: () -> T): T? {
        if (Thread.currentThread() === thread) return f()
        if (!thread.isAlive || quit || booting) return null
        var r: T? = null
        val l = CountDownLatch(1)
        post { try { r = f() } finally { l.countDown() } }
        l.await(15, TimeUnit.SECONDS)
        return r
    }
    fun say(s: String) { note = s; noteSerial++ }
    fun fail(s: String) { error = s }

    // ================================================================ start / stop
    fun options(core: String): Map<String, String> {
        val o = LinkedHashMap<String, String>()
        if (!game.sys.dual) {
            o += mapOf("mgba_skip_bios" to "ON", "mgba_use_bios" to "OFF", "mgba_solar_sensor_level" to "0", "mgba_sgb_borders" to "OFF",
                "mgba_frameskip" to "disabled", "mgba_idle_optimization" to "Remove Known", "mgba_gb_model" to "Autodetect")
            when (Cfg.str("gb_colors", "auto")) {
                "original" -> { o["mgba_gb_model"] = "DMG"; o["mgba_gb_colors"] = "DMG Green" }
                "sgb" -> { o["mgba_gb_model"] = "SGB"; o["mgba_sgb_borders"] = "ON" }
            }
            o["mgba_color_correction"] = if (Cfg.bool("color_correction", true)) "Auto" else "OFF"
        } else {
            o += mapOf("melonds_console_mode" to "ds", "melonds_sysfile_mode" to "builtin", "melonds_boot_mode" to "direct",
                "melonds_render_mode" to "software", "melonds_threaded_renderer" to "enabled", "melonds_firmware_language" to if (Cfg.german) "de" else "en",
                "melonds_touch_mode" to "touch", "melonds_number_of_screen_layouts" to "1", "melonds_screen_layout1" to "top-bottom",
                "melonds_mic_input" to "blow", "melonds_mic_input_active" to "hold", "melonds_show_cursor" to "disabled",
                "melonds_network_mode" to "disabled", "melonds_show_unsupported_features" to "disabled", "melonds_show_current_layout" to "disabled",
                "melonds_show_bios_warnings" to "disabled", "melonds_show_mic_state" to "disabled", "melonds_show_lid_state" to "disabled",
                "melonds_show_camera_state" to "disabled", "melonds_show_sensor_reading" to "disabled",
                "melonds_firmware_username" to "guess_username",
                "desmume_pointer_type" to "touch", "desmume_firmware_language" to if (Cfg.german) "German" else "English",
                "desmume_cpu_mode" to "jit", "desmume_frameskip" to "0")
        }
        Hooks.addOn?.coreOptions(game, o)
        o += Cfg.coreOptions(core)
        return o
    }

    private fun boot(): Boolean {
        val special = try { Hooks.addOn?.prepare(ctx, game) { progress = it } } catch (e: Throwable) {
            Log.e(TAG, "prepare", e); error = e.message ?: "$e"; return false
        }
        if (quit) return false
        val errs = StringBuilder()
        val list = game.sys.cores.let { if (it.size > 1 && Cfg.bool("alt_core", false)) it.reversed() else it }
        for (c in list) {
            val kv = options(c).flatMap { listOf(it.key, it.value) }.toTypedArray()
            var e = Native.open("lib${c}_libretro.so", Dirs.system.path, Dirs.saves.path, kv, if (Cfg.german) 4 else 0)
            if (e == null) {
                e = try {
                    val fd = if (special != null) android.os.ParcelFileDescriptor.open(special, android.os.ParcelFileDescriptor.MODE_READ_ONLY) else game.open(ctx)
                    loadedPath = special?.path ?: game.file?.path
                    fd?.use { Native.load(it.fd, special?.path ?: game.file?.path ?: "/${game.name}") } ?: if (fd == null) "open" else null
                } catch (x: Exception) { x.message ?: "$x" }
                if (e == null) { coreId = c; coreTitle = Native.coreName(); return true }
                Native.close()
            }
            errs.append("$c: $e\n")
        }
        Log.e(TAG, "start failed: $errs")
        error = t("This file cannot be started.", "Diese Datei lässt sich nicht starten.") + "\n" + errs.trim()
        return false
    }

    private fun main() {
        Process.setThreadPriority(Process.THREAD_PRIORITY_URGENT_DISPLAY)
        settle()                       // a previous session may still be writing
        if (game.sys.dual) Log.i(TAG, "fast cores: ${Native.fastCores()}")      // after settle(): the writing thread stays free
        try {
            if (boot()) {
                loadSram()
                readCheats()
                applyCheats()
                Native.stats(stat)
                fps = stat[0]
                Hooks.addOn?.started(this)
                rewindOk = !game.sys.dual && Hooks.addOn?.allowRewind(this) != false
                if (resume) { val f = stateFile(game.stem, "auto"); if (f.exists()) loadFile(f) }
                val g = Cfg.game(game.stem)
                Cfg.setGame(game.stem, "last", System.currentTimeMillis())
                Cfg.setGame(game.stem, "launches", g.optInt("launches") + 1)
                Native.soundVolume(Cfg.volume)
                if (error == null && !quit) {
                    synchronized(lock) { booting = false; pendingWindow?.let { w -> cmds.add { window(w) } }; pendingWindow = null }
                    ready = true; loop()
                }
                Hooks.addOn?.stopping(this)
                checkSram(true)
                if (ready && Cfg.bool("resume", true) && Hooks.addOn?.allowStates(this) != false) writeState(stateFile(game.stem, "auto"))
                Native.close()
                keepTime()
            }
        } catch (e: Throwable) {
            Log.e(TAG, "emulation", e)
            error = e.message ?: e.toString()
            runCatching { checkSram(true); Native.close() }
        } finally {
            Native.window(null)
            Native.destroyGfx()
            quit = true
            while (true) (cmds.poll() ?: break).let { runCatching { it() } }
            settle()
            ended = true
            if (active === this) active = null
            android.os.Handler(android.os.Looper.getMainLooper()).post { onEnd?.invoke() }
        }
    }

    private fun keepTime() { Cfg.setGame(game.stem, "playtime", Cfg.game(game.stem).optLong("playtime") + playNs / 1_000_000_000); playNs %= 1_000_000_000 }
    /** Leaving was requested; while the game is still being prepared this takes a moment. */
    var leaving by mutableStateOf(false); private set
    fun stop() { leaving = true; quit = true; synchronized(lock) { lock.notifyAll() } }
    fun join() { if (thread.isAlive && !booting) thread.join(20000) }

    // ================================================================ window
    fun setWindow(s: Surface?) {
        synchronized(lock) { if (booting) { pendingWindow = s; return } }
        call { window(s) }
    }
    private fun window(s: Surface?) {
        Native.window(s)
        hasWindow = s != null
        dirtyPicture = true
    }
    fun setView(w: Int, h: Int, pic: RectF, land: Boolean) { viewW = w; viewH = h; area = pic; landscape = land; repaint() }
    fun repaint() { post { dirtyPicture = true } }

    val layoutKey get() = if (landscape) "nds_layout_landscape" else "nds_layout_portrait"
    var layout: String
        get() = Cfg.str(layoutKey, if (landscape) "left-right" else "top-bottom")
        set(v) { Cfg.set(layoutKey, v); repaint() }

    /** Portrait, one screen: lower edge of the picture in pixels, free space for texts of an add-on begins there; otherwise 0 */
    var pictureBottom by mutableIntStateOf(0); private set

    private fun place() {
        nQuads = 0
        val a = area
        if (a.width() <= 0 || frameW == 0) return
        fun put(sy: Float, sh: Float, r: RectF, sw: Float = 1f) {
            val o = nQuads++ * 9
            quads[o] = (1 - sw) / 2; quads[o + 1] = sy; quads[o + 2] = sw; quads[o + 3] = sh
            quads[o + 4] = floor(r.left); quads[o + 5] = floor(r.top); quads[o + 6] = floor(r.width()); quads[o + 7] = floor(r.height()); quads[o + 8] = 1f
        }
        val whole = Cfg.bool("integer_scale", false)
        fun scale(w: Float, h: Float, aw: Float, ah: Float): Float { val s = min(aw / w, ah / h); return if (whole && s >= 1) floor(s) else s }
        val top = !landscape && Cfg.bool("touch_controls", true)
        if (!game.sys.dual) {
            val s = scale(frameW.toFloat(), frameH.toFloat(), a.width(), a.height())
            val w = frameW * s; val h = frameH * s
            val x = a.centerX() - w / 2; val y = if (top) a.top + (a.height() - h) / 2 else a.centerY() - h / 2
            put(0f, 1f, RectF(x, y, x + w, y + h))
            pictureBottom = if (landscape) 0 else (y + h).toInt()
            touchRect = null
            return
        }
        val h = frameH / 2f; val w = h * game.sys.ratio; val lw = game.sys.lower
        val up: RectF?; val low: RectF?
        when (val l = layout) {
            "left-right", "right-left" -> {
                val s = scale(w * 2, h, a.width(), a.height()); val x = a.centerX() - w * s; val y = a.centerY() - h * s / 2
                val p = RectF(x, y, x + w * s, y + h * s); val q = RectF(p.right, y, p.right + w * s, y + h * s)
                up = if (l[0] == 'l') p else q; low = if (l[0] == 'l') q else p
            }
            "top", "bottom" -> {
                val s = scale(if (l == "top") w else w * lw, h, a.width(), a.height()); val x = a.centerX() - w * s / 2; val y = a.centerY() - h * s / 2
                val p = RectF(x, y, x + w * s, y + h * s)
                up = if (l == "top") p else null; low = if (l == "top") null else p
            }
            "largescreen-top", "largescreen-bottom" -> {
                // large picture plus a small one beside (wide area) or below (tall area)
                val wide = a.width() / a.height() > w / h
                val s: Float
                val big: RectF; val small: RectF
                if (wide) {
                    s = min(a.height() / h, a.width() / (w * 1.36f)); val m = s * 0.36f
                    val x = a.centerX() - w * (s + m) / 2; val y = a.centerY() - h * s / 2
                    big = RectF(x, y, x + w * s, y + h * s); small = RectF(big.right, big.bottom - h * m, big.right + w * m, big.bottom)
                } else {
                    s = min(a.width() / w, a.height() / (h * 1.4f)); val m = min(s, (a.height() - h * s) / h)
                    val x = a.centerX() - w * s / 2; val y = a.centerY() - h * (s + m) / 2
                    big = RectF(x, y, x + w * s, y + h * s); small = RectF(a.centerX() - w * m / 2, big.bottom, a.centerX() + w * m / 2, big.bottom + h * m)
                }
                up = if (l.endsWith("top")) big else small; low = if (l.endsWith("top")) small else big
            }
            else -> {
                val s = scale(w, h * 2, a.width(), a.height()); val x = a.centerX() - w * s / 2; val y = a.centerY() - h * s
                val p = RectF(x, y, x + w * s, y + h * s); val q = RectF(x, p.bottom, p.right, p.bottom + h * s)
                up = if (l == "bottom-top") q else p; low = if (l == "bottom-top") p else q
            }
        }
        up?.let { put(0f, 0.5f, it) }
        low?.inset(low.width() * (1 - lw) / 2, 0f)      // a narrower lower screen sits in the middle
        low?.let { put(0.5f, 0.5f, it, lw) }
        touchRect = low
    }

    private fun draw(): Boolean {
        Native.stats(stat)
        val w = stat[3].toInt(); val h = stat[4].toInt()
        if (w != frameW || h != frameH || dirtyPicture) { frameW = w; frameH = h; place(); dirtyPicture = false }
        val mode = when (Cfg.filter) { "soft" -> 1; "lcd" -> 2; else -> 0 }
        return Native.draw(quads, nQuads, mode, if (Cfg.bool("black_background", false) || landscape) 0 else 0x0E1016)
    }

    // ================================================================ main loop
    fun held(h: Hot) = (touchHold or padHold) shr h.ordinal and 1 == 1

    private fun loop() {
        var last = System.nanoTime()
        var acc = 0.0
        var sound = false
        var infoT = last; var infoFrames = 0L; var cost = 0.0
        var audio0 = 0.0; var measure = 0
        // demanding scenes: a short queue of finished pictures evens out single slow ones
        var free = false; var calm = 0
        while (!quit) {
            while (true) (cmds.poll() ?: break).invoke()
            if (quit) break
            val idle = paused || menuOpen || blocked || !visible || !hasWindow
            if (idle) {
                if (sound && !(blocked && keepSound && visible)) { Native.soundStop(); sound = false }
                checkSram(false)
                if (hasWindow && dirtyPicture) { draw(); draw() }
                synchronized(lock) { if (cmds.isEmpty() && !quit) lock.wait(if (blocked) 15 else 100) }
                if (blocked && visible) Hooks.addOn?.idle(this)
                last = System.nanoTime(); acc = 0.0; infoT = last; infoFrames = frames
                continue
            }
            if (!sound || Native.soundBroken()) { sound = Native.soundStart(Cfg.int("audio_latency", 64)); if (!sound) sound = true }
            val now = System.nanoTime()
            val hz = displayHz.toDouble().coerceIn(30.0, 240.0)
            val period = 1 / hz
            val dt = min((now - last) / 1e9, 0.1)
            last = now
            playNs += (dt * 1e9).toLong()
            val slow = held(Hot.SLOWMO)
            val rew = held(Hot.REWIND) && rewindOk && Cfg.bool("rewind", true)
            val ff = (fast || held(Hot.FF_HOLD)) && !rew && !slow
            if (ff) {
                val sp = Cfg.ffSpeed
                acc = min(acc + dt * fps * (if (sp == 0) 1000 else sp), 60.0)
                var n = floor(acc).toInt()
                acc -= n
                // slow scenes: less picture updates, more emulated frames
                val budget = if (cost > 4e-3) period * 1.9 else period * 0.8
                while (n-- > 0) {
                    val t0 = System.nanoTime()
                    step(false)
                    cost = cost * 0.9 + (System.nanoTime() - t0) / 1e9 * 0.1
                    if ((System.nanoTime() - now) / 1e9 + cost > budget) { acc = 0.0; break }
                }
            } else {
                val rate = fps * if (slow) Cfg.float("slowmo_speed", 0.5f).toDouble() else 1.0
                var n: Int
                val locked = abs(rate / hz - 1) < 0.02
                if (free && locked && !rew) { n = 1; acc = 0.0 }      // the display thread sets the pace
                else if (locked) {          // one frame per screen refresh
                    acc = (acc + dt * hz - 1) * 0.995
                    n = 1
                    if (acc > 1.8) { n = min(3, 1 + acc.toInt()); acc -= n - 1 }
                    else if (acc < -3) { n = 0; acc += 1; Thread.sleep((period * 1000).toLong()) }
                } else {
                    acc = min(acc + dt * rate, 4.0)
                    n = floor(acc + 1e-3).toInt()
                    if (highRate && heavy && n > 1) n = if (acc >= 3) 2 else 1      // catch up in small steps, so most pictures are shown
                    acc -= n
                }
                if (rew) {
                    if (n > 0) { var any = false; repeat(n) { if (Native.rewindPop()) any = true }; if (any) Native.run(0, 0, 0, false, true, false) }
                } else repeat(n) { step(true) }
            }
            // some systems report an imprecise frame rate: measure it by the amount of sound
            if (measure in 0..400 && !ff && !rew && !slow) {
                Native.stats(stat)
                if (++measure == 60) { audio0 = stat[2]; infoFrames = frames; measureFrom = frames }
                if (measure == 400) {
                    val f = frames - measureFrom
                    val eff = if (stat[2] > audio0) stat[1] / ((stat[2] - audio0) / f) else fps
                    if (abs(eff / fps - 1) > 0.004 && eff > 20 && eff < 120) { Log.i(TAG, "frame rate $fps -> $eff"); fps = eff }
                    measure = -1
                }
            } else if (measure > 0) measure = 0
            val t1 = System.nanoTime()
            draw()
            drawNs += System.nanoTime() - t1
            checkSram(false)
            Native.message()?.let { if (it.isNotBlank()) say(it) }
            if (now - infoT > 1_000_000_000L) {
                val s = (now - infoT) / 1e9
                Native.stats(stat)
                info = "%.1f fps · %.0f Hz · %d".format(Locale.US, (frames - infoFrames) / s, hz, stat[5].toInt())
                if (Cfg.bool("show_fps", false)) Log.i(TAG, "stat $info fill=${stat[6].toInt()} slow=$late worst=${worst / 1000000}ms step=${stepNs / 100000 / max(1, stepN) / 10f} draw=${drawNs / 100000 / max(1, stepN) / 10f} free=$free")
                val mean = stepNs / 1e9 / max(1, stepN)
                calm = if (mean < period * 0.6) calm + 1 else 0
                if (game.sys.dual) Native.fastCores()
                heavy = mean > period * 0.6
                // Without touches some devices slow the processor down although the game is late; a higher refresh rate prevents that.
                if (!highRate && !ff && !rew && !slow && Hooks.addOn?.demanding(this) == true) {
                    tooSlow = if ((frames - infoFrames) / s < fps * 0.95) tooSlow + 1 else 0
                    if (tooSlow >= 4) { highRate = true; Log.i(TAG, "higher refresh rate requested") }
                }
                val f = if (ff || rew || slow) false else if (free) calm < 4 else late >= 5 && mean > period * 0.6
                if (f != free) { free = f; acc = 0.0; Native.pictureQueue(if (f) 2 else 0) }
                infoT = now; infoFrames = frames; late = 0; worst = 0; stepNs = 0; drawNs = 0; stepN = 0
            }
            if (!ff) { val took = System.nanoTime() - now; if (took > worst) worst = took; if (dt > period * 1.6) late++ }
        }
        if (sound) Native.soundStop()
    }
    /** the game does not reach its speed: the screen asks for a refresh rate above 60 Hz until the game is left */
    var highRate by mutableStateOf(false); private set
    private var heavy = false
    private var tooSlow = 0
    private var measureFrom = 0L
    private var late = 0
    private var worst = 0L
    private var stepNs = 0L
    private var drawNs = 0L
    private var stepN = 0

    private fun step(audio: Boolean) {
        val t0 = System.nanoTime()
        var j = buttons()
        val on = frames / 3 % 2 == 0L
        if (held(Hot.TURBO_A)) j = if (on) j or (1 shl Btn.A.bit) else j and (1 shl Btn.A.bit).inv()
        if (held(Hot.TURBO_B)) j = if (on) j or (1 shl Btn.B.bit) else j and (1 shl Btn.B.bit).inv()
        if (j and 0x30 == 0x30) j = j and 0x30.inv()        // no opposite directions
        if (j and 0xC0 == 0xC0) j = j and 0xC0.inv()
        if (held(Hot.MIC)) j = j or (1 shl 14)
        val add = Hooks.addOn
        if (add != null) j = add.joypad(this, j)
        Native.run(j, (ptrX * 65534 - 32767).toInt(), (ptrY * 65534 - 32767).toInt(), penDown(), true, audio)
        frames++
        add?.frame(this)
        if (rewindOk && frames % 3 == 0L && Cfg.bool("rewind", true)) Native.rewindPush()
        stepNs += System.nanoTime() - t0; stepN++
    }

    // ================================================================ actions
    fun action(h: Hot) {
        when (h) {
            Hot.FF_TOGGLE -> { fast = !fast; say(if (fast) t("Fast-forward ", "Vorspulen ") + ffLabel() else t("Normal speed", "Normales Tempo")) }
            Hot.FF_FASTER, Hot.FF_SLOWER -> speed(h == Hot.FF_FASTER)
            Hot.QSAVE -> save(Cfg.slot(game.stem))
            Hot.QLOAD -> load(Cfg.slot(game.stem))
            Hot.SLOT_NEXT, Hot.SLOT_PREV -> {
                val n = (Cfg.slot(game.stem) + (if (h == Hot.SLOT_NEXT) 0 else -2) + SLOTS) % SLOTS + 1
                Cfg.setGame(game.stem, "slot", n)
                val tm = stateTime(stateFile(game.stem, slotName(n)))
                say("Slot $n (" + (if (tm > 0) fmtDate(tm) else t("empty", "leer")) + ")")
            }
            Hot.SCREENSHOT -> screenshot()
            Hot.PAUSE -> { paused = !paused; say(if (paused) "Pause" else t("Resumed", "Weiter")); post { } }
            Hot.FRAME_ADVANCE -> { paused = true; post { step(false); dirtyPicture = true } }
            Hot.LAYOUT -> if (game.sys.dual) { layout = LAYOUTS[(LAYOUTS.indexOf(layout) + 1) % LAYOUTS.size]; say(layoutName(layout)) }
            Hot.SWAP -> if (game.sys.dual) { layout = LAYOUTS[LAYOUTS.indexOf(layout).coerceAtLeast(0) xor 1]; say(layoutName(layout)) }
            else -> {}
        }
    }
    fun ffLabel() = if (Cfg.ffSpeed == 0) "max." else "${Cfg.ffSpeed}×"
    private fun speed(up: Boolean) {
        var i = FF_STEPS.indexOf(Cfg.ffSpeed).coerceAtLeast(0)
        if (up) { if (fast) i = min(FF_STEPS.size - 1, i + 1); fast = true }
        else if (!fast || i == 0) { fast = false; say(t("Normal speed (1×)", "Normales Tempo (1×)")); return }
        else i--
        Cfg.set("ff_speed", FF_STEPS[i])
        say(t("Speed ", "Tempo ") + ffLabel())
    }
    fun autoState() = writeState(stateFile(game.stem, "auto"))
    fun reset() = post { Native.reset(); Native.rewindClear(); dirtyPicture = true }

    // ================================================================ saves of the game itself
    private fun loadSram() {
        if (sramFile.exists()) Native.setMemory(0, sramFile.readBytes())
        sramHash = Native.memoryHash(0)
        if (rtcFile.exists()) Native.setMemory(1, rtcFile.readBytes())
    }
    /** Add-ons change the save memory: next check compares again. */
    fun checkSram(force: Boolean) {
        val now = System.nanoTime()
        if (!force && now - lastSramCheck < 1_500_000_000L) return
        lastSramCheck = now
        val h = Native.memoryHash(0)
        if (h == 0L || h == sramHash && sramFile.exists()) { if (force) saveRtc(); return }
        val d = Native.memory(0) ?: return
        sramHash = h
        if (d.all { it == 0.toByte() } || d.all { it == (-1).toByte() }) return     // never write an empty save
        val first = !backedUp
        backedUp = true
        val rtc = Native.memory(1)
        io.execute {
            try {
                if (first && sramFile.exists()) backup(sramFile, game.stem)
                writeAtomic(sramFile, d)
                if (rtc != null) writeAtomic(rtcFile, rtc)
            } catch (e: Exception) { Log.e(TAG, "save", e); say(t("Could not write the save file!", "Spielstand konnte nicht geschrieben werden!")) }
        }
    }
    private fun saveRtc() { val r = Native.memory(1) ?: return; io.execute { runCatching { writeAtomic(rtcFile, r) } } }
    private fun backup(f: File, stem: String) {
        val stamp = SimpleDateFormat("yyyyMMdd_HHmmss", Locale.US).format(Date())
        f.copyTo(File(Dirs.backups, "${stem}_$stamp.srm"), true)
        val re = Regex(Regex.escape(stem) + """_\d{8}_\d{6}\.srm""")
        Dirs.backups.listFiles()?.filter { re.matches(it.name) }?.sortedBy { it.name }?.dropLast(10)?.forEach { it.delete() }
    }

    // ================================================================ save states
    private fun picture(): Bitmap? {
        val r = Native.frame(pix)
        if (r == 0) return null
        val w = r ushr 16; val h = r and 0xFFFF
        return Bitmap.createBitmap(pix, 0, w, w, h, Bitmap.Config.ARGB_8888)
    }
    private fun png(b: Bitmap) = ByteArrayOutputStream().also { b.compress(Bitmap.CompressFormat.PNG, 100, it) }.toByteArray()

    private fun writeState(f: File, done: ((Boolean) -> Unit)? = null) {
        val st = Native.serialize()
        if (st == null) { done?.invoke(false); return }
        val pic = picture()
        val meta = JSONObject().put("time", System.currentTimeMillis() / 1000.0).put("core", coreId).put("frames", frames).toString().toByteArray()
        io.execute {
            val ok = runCatching {
                val z = Deflater(1)
                z.setInput(st); z.finish()
                val o = ByteArrayOutputStream(st.size / 6 + 1024)
                o.write(stateMagic.toByteArray())
                for (i in 0..3) o.write(meta.size shr (8 * i) and 255)
                o.write(meta)
                val buf = ByteArray(1 shl 16)
                while (!z.finished()) o.write(buf, 0, z.deflate(buf))
                z.end()
                writeAtomic(f, o.toByteArray())
                if (pic != null) writeAtomic(File(f.path + ".png"), png(pic))
            }.onFailure { Log.e(TAG, "state", it) }.isSuccess
            statesRev++
            done?.invoke(ok)
        }
    }
    private fun loadFile(f: File): Boolean {
        val b = f.readBytes()
        val st: ByteArray
        if (b.size > 10 && String(b, 0, 6, Charsets.ISO_8859_1) in MAGICS) {
            val n = (b[6].toInt() and 255) or (b[7].toInt() and 255 shl 8)
            val meta = JSONObject(String(b, 10, n))
            val c = meta.optString("core")
            if (c.isNotEmpty() && c != coreId) { say(t("This state belongs to another emulation core.", "Speicherstand stammt von einem anderen Emulator-Kern.")); return false }
            val z = Inflater()
            z.setInput(b, 10 + n, b.size - 10 - n)
            val o = ByteArrayOutputStream(b.size * 6)
            val buf = ByteArray(1 shl 16)
            while (!z.finished()) { val k = z.inflate(buf); if (k == 0 && (z.needsInput() || z.needsDictionary())) break; o.write(buf, 0, k) }
            z.end()
            st = o.toByteArray()
        } else st = b
        val ok = Native.unserialize(st)
        if (ok) { Native.rewindClear(); Native.soundClear(); Native.run(0, 0, 0, false, true, false); dirtyPicture = true }
        return ok
    }
    fun save(slot: Int) = post {
        if (Hooks.addOn?.allowStates(this) == false) { say(t("Save states are locked.", "Speicherstände sind gesperrt.")); return@post }
        writeState(stateFile(game.stem, slotName(slot))) { ok ->
            say(if (ok) t("Saved in slot $slot", "In Slot $slot gespeichert") else t("Saving failed", "Speichern fehlgeschlagen")) }
    }
    fun load(slot: Int) = loadState(slotName(slot), "Slot $slot")
    fun loadState(name: String, label: String) = post {
        if (Hooks.addOn?.allowStates(this) == false) { say(t("Save states are locked.", "Speicherstände sind gesperrt.")); return@post }
        settle()
        val f = stateFile(game.stem, name)
        if (!f.exists()) { say("$label: " + t("empty", "leer")); return@post }
        val n = noteSerial
        if (runCatching { loadFile(f) }.getOrDefault(false)) say(label + t(" loaded", " geladen"))
        else if (n == noteSerial) say(t("Loading failed", "Laden fehlgeschlagen"))
    }
    /** App goes to the background: everything must be on disk, the system may end the app at any time. */
    fun background() {
        visible = false
        call { checkSram(true); keepTime(); if (ready && Cfg.bool("resume", true) && Hooks.addOn?.allowStates(this) != false) writeState(stateFile(game.stem, "auto")) }
        settle()
    }
    fun foreground() { visible = true; post { dirtyPicture = true } }

    fun touchStates() { statesRev++ }
    fun screenshot() = post {
        val p = picture() ?: return@post
        io.execute {
            val f = File(Dirs.screenshots, game.stem + "_" + SimpleDateFormat("yyyyMMdd_HHmmss", Locale.US).format(Date()) + ".png")
            val big = Bitmap.createScaledBitmap(p, p.width * 3, p.height * 3, false)
            say(if (runCatching { writeAtomic(f, png(big)) }.isSuccess) t("Screenshot saved", "Screenshot gespeichert") else t("Screenshot failed", "Screenshot fehlgeschlagen"))
        }
    }
    /** Small picture for menus. */
    fun preview(): Bitmap? = call { picture() }

    // ================================================================ cheats
    private val cheatFile = File(Dirs.cheats, game.stem + ".json")
    private fun readCheats() {
        runCatching { val a = JSONArray(cheatFile.readText()); for (i in 0 until a.length()) a.getJSONObject(i).let { cheats += Cheat(it.optString("name"), it.optString("code"), it.optBoolean("enabled")) } }
    }
    private fun applyCheats() {
        if (cheats.isNotEmpty() || cheatsUsed) Native.cheats(cheats.filter { it.on && it.code.isNotBlank() }.map { it.code.trim().replace('\n', '+') }.toTypedArray())
        cheatsUsed = cheats.isNotEmpty()
    }
    private var cheatsUsed = false
    fun setCheats(l: List<Cheat>) = post {
        cheats.clear(); cheats += l
        val a = JSONArray(); l.forEach { a.put(JSONObject().put("name", it.name).put("code", it.code).put("enabled", it.on)) }
        runCatching { writeAtomic(cheatFile, a.toString(1).toByteArray()) }
        applyCheats()
    }
}
