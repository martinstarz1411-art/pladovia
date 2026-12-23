// Pladovia. SPDX-License-Identifier: GPL-3.0-or-later
package app.pladovia.core

import android.content.Context
import android.content.Intent
import android.content.pm.ActivityInfo
import android.hardware.display.DisplayManager
import android.media.AudioAttributes
import android.media.AudioFocusRequest
import android.media.AudioManager
import android.os.Bundle
import android.view.KeyEvent
import android.view.MotionEvent
import android.view.WindowManager
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.runtime.*
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat

open class RetroActivity : ComponentActivity(), DisplayManager.DisplayListener, android.hardware.input.InputManager.InputDeviceListener {
    private var session by mutableStateOf<Session?>(null)
    private val stack = mutableStateListOf<String>()
    private lateinit var audio: AudioManager
    private var focus: AudioFocusRequest? = null

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        Cfg.init(applicationContext)
        Hooks0.ctx = applicationContext
        Hooks.addOn?.init(applicationContext)
        Hooks.launch = { g, r -> launch(g, r) }
        Hooks.leave = { leave() }
        audio = getSystemService(Context.AUDIO_SERVICE) as AudioManager
        volumeControlStream = AudioManager.STREAM_MUSIC
        enableEdgeToEdge(SystemBarStyle.dark(0), SystemBarStyle.dark(0))
        if (android.os.Build.VERSION.SDK_INT >= 28) window.attributes = window.attributes.apply { layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES }
        (getSystemService(Context.DISPLAY_SERVICE) as DisplayManager).registerDisplayListener(this, null)
        (getSystemService(Context.INPUT_SERVICE) as android.hardware.input.InputManager).registerInputDeviceListener(this, null)
        setContent {
            RetroTheme {
                androidx.compose.material3.Surface(color = Night) {
                    val s = session
                    val o = Cfg.str("orientation", "auto")
                    LaunchedEffect(o) { requestedOrientation = when (o) { "portrait" -> ActivityInfo.SCREEN_ORIENTATION_SENSOR_PORTRAIT; "landscape" -> ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE; else -> ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED } }
                    LaunchedEffect(s, s?.highRate) { immersive(s != null) }
                    if (s != null) key(s) { PlayScreen(s) { leave() } }
                    else {
                        LibraryScreen(::play, { stack.add(it) }, ::toast)
                        stack.lastOrNull()?.let { r -> key(r) { BackHandler { stack.removeAt(stack.lastIndex) }; Route(r, { if (stack.isNotEmpty()) stack.removeAt(stack.lastIndex) }) { stack.add(it) } } }
                    }
                    Hooks.addOn?.Layer()
                }
            }
        }
        if (b == null) external(intent)
    }
    override fun onNewIntent(i: Intent) { super.onNewIntent(i); setIntent(i); external(i) }
    /** Start by a launcher shortcut or a test: name of a game that is already in the library. */
    private fun external(i: Intent) {
        if (i.hasExtra("fps")) Cfg.set("show_fps", i.getBooleanExtra("fps", false))
        val n = i.getStringExtra("game") ?: return
        Thread { val g = Library.scan(this).firstOrNull { it.name == n || it.stem == n }; runOnUiThread { if (g != null && session == null) play(g, i.getBooleanExtra("resume", true)) } }.start()
    }

    fun toast(s: String) = Toast.makeText(this, s, Toast.LENGTH_SHORT).show()

    fun play(g: Game, resume: Boolean) {
        if (session != null || Session.active != null) return
        stack.clear()
        val s = Session(applicationContext, g, resume)
        s.displayHz = display0()?.refreshRate ?: 60f
        s.onEnd = { if (session === s && s.error == null) session = null; Lib.rev++ }
        session = s
        s.start()
        focus(true)
    }
    /** like play, but leaves a running game first */
    private fun launch(g: Game, resume: Boolean) {
        val s = session
        if (s == null) { stack.clear(); play(g, resume); return }
        s.onEnd = { session = null; Lib.rev++; window.decorView.post { play(g, resume) } }
        if (s.ended) s.onEnd?.invoke() else s.stop()
    }
    fun leave() {
        val s = session ?: return
        if (s.ended) { session = null; focus(false); return }
        s.onEnd = { session = null; Lib.rev++; focus(false) }
        s.stop()
    }

    @Suppress("DEPRECATION") private fun display0() = if (android.os.Build.VERSION.SDK_INT >= 30) display else windowManager.defaultDisplay
    override fun onDisplayChanged(id: Int) { val r = display0()?.refreshRate ?: return; session?.displayHz = r }
    override fun onDisplayAdded(id: Int) {}
    override fun onDisplayRemoved(id: Int) {}
    override fun onInputDeviceAdded(id: Int) {}
    override fun onInputDeviceChanged(id: Int) {}
    override fun onInputDeviceRemoved(id: Int) = Pads.removed(id)

    private fun immersive(on: Boolean) {
        val c = WindowCompat.getInsetsController(window, window.decorView)
        if (on) { c.hide(WindowInsetsCompat.Type.systemBars()); c.systemBarsBehavior = WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE; window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON) }
        else { c.show(WindowInsetsCompat.Type.systemBars()); window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON) }
        window.attributes = window.attributes.apply { preferredRefreshRate = if (on) gameHz() else 0f }
    }
    /** 60 Hz fits the games; for [Session.highRate] a multiple of it, otherwise the highest rate of the display */
    fun gameHz(): Float {
        if (session?.highRate != true) return 60f
        val m = display0()?.mode ?: return 60f
        val r = display0()!!.supportedModes.filter { it.physicalWidth == m.physicalWidth && it.physicalHeight == m.physicalHeight && it.refreshRate > 62f }.map { it.refreshRate }
        return r.filter { kotlin.math.abs(it / 60f - Math.round(it / 60f)) < .02f }.minOrNull() ?: r.maxOrNull() ?: 60f
    }
    private fun focus(on: Boolean) {
        focus?.let { audio.abandonAudioFocusRequest(it) }; focus = null
        if (on) focus = AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN)
            .setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_GAME).setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build())
            .setOnAudioFocusChangeListener { Native.soundVolume(if (it > 0) Cfg.volume else if (it == AudioManager.AUDIOFOCUS_LOSS_TRANSIENT_CAN_DUCK) Cfg.volume * .3f else 0f) }
            .build().also { audio.requestAudioFocus(it) }
    }

    override fun onStart() { super.onStart(); session?.foreground(); if (session != null) { focus(true); Native.soundVolume(Cfg.volume) } }
    override fun onStop() { Pads.release(); session?.background(); Cfg.flush(); super.onStop() }
    override fun onWindowFocusChanged(f: Boolean) { super.onWindowFocusChanged(f); if (f && session != null) immersive(true) }
    override fun onDestroy() {
        (getSystemService(Context.DISPLAY_SERVICE) as DisplayManager).unregisterDisplayListener(this)
        (getSystemService(Context.INPUT_SERVICE) as android.hardware.input.InputManager).unregisterInputDeviceListener(this)
        session?.let { it.onEnd = null; it.stop(); it.join() }
        focus(false); Cfg.flush()
        super.onDestroy()
    }

    // ---- controllers and keyboards
    private val playing get() = session?.let { it.ready && !it.menuOpen } == true
    /** Controller buttons that went down in a menu. Letting go of the button that opened the menu must not close it again. */
    private val menuKeys = HashSet<Int>()
    override fun dispatchKeyEvent(e: KeyEvent): Boolean {
        if (Pads.key(e, playing)) { menuKeys -= e.keyCode; return true }
        if (Pads.isPad(e.device) && !playing) {
            if (e.action == KeyEvent.ACTION_DOWN && e.repeatCount == 0) menuKeys += e.keyCode
            else if (e.keyCode !in menuKeys) return true
            if (e.action == KeyEvent.ACTION_UP) menuKeys -= e.keyCode
            val right = Cfg.str("menu_confirm", "bottom") == "right"
            val to = when (e.keyCode) { KeyEvent.KEYCODE_BUTTON_A -> if (right) KeyEvent.KEYCODE_BACK else KeyEvent.KEYCODE_DPAD_CENTER; KeyEvent.KEYCODE_BUTTON_B -> if (right) KeyEvent.KEYCODE_DPAD_CENTER else KeyEvent.KEYCODE_BACK
                KeyEvent.KEYCODE_BUTTON_MODE, KeyEvent.KEYCODE_BUTTON_START -> if (session != null) KeyEvent.KEYCODE_BACK else 0; else -> 0 }
            if (to == KeyEvent.KEYCODE_BACK) { if (e.action == KeyEvent.ACTION_UP) onBackPressedDispatcher.onBackPressed(); return true }
            if (to != 0) return super.dispatchKeyEvent(KeyEvent(e.downTime, e.eventTime, e.action, to, e.repeatCount, e.metaState))
        }
        return super.dispatchKeyEvent(e)
    }
    override fun dispatchGenericMotionEvent(e: MotionEvent): Boolean = Pads.motion(e, playing) || super.dispatchGenericMotionEvent(e)
}
