// Pladovia. SPDX-License-Identifier: GPL-3.0-or-later
package app.pladovia.core

import android.view.InputDevice
import android.view.KeyEvent
import android.view.MotionEvent
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import org.json.JSONObject
import kotlin.math.abs

/** Controllers and keyboards: turns events into input names ("a", "dpup", "leftx-", key names) and these into actions. */
object Pads {
    val SETUP = listOf("a", "b", "x", "y", "dpup", "dpdown", "dpleft", "dpright", "leftshoulder", "rightshoulder", "triggerleft", "triggerright",
        "back", "start", "leftstick", "rightstick", "leftx-", "leftx+", "lefty-", "lefty+")
    private val KEYS = mapOf(KeyEvent.KEYCODE_BUTTON_A to "a", KeyEvent.KEYCODE_BUTTON_B to "b", KeyEvent.KEYCODE_BUTTON_X to "x", KeyEvent.KEYCODE_BUTTON_Y to "y",
        KeyEvent.KEYCODE_DPAD_UP to "dpup", KeyEvent.KEYCODE_DPAD_DOWN to "dpdown", KeyEvent.KEYCODE_DPAD_LEFT to "dpleft", KeyEvent.KEYCODE_DPAD_RIGHT to "dpright",
        KeyEvent.KEYCODE_BUTTON_L1 to "leftshoulder", KeyEvent.KEYCODE_BUTTON_R1 to "rightshoulder", KeyEvent.KEYCODE_BUTTON_L2 to "triggerleft",
        KeyEvent.KEYCODE_BUTTON_R2 to "triggerright", KeyEvent.KEYCODE_BUTTON_START to "start", KeyEvent.KEYCODE_BUTTON_SELECT to "back",
        KeyEvent.KEYCODE_BUTTON_THUMBL to "leftstick", KeyEvent.KEYCODE_BUTTON_THUMBR to "rightstick", KeyEvent.KEYCODE_BUTTON_MODE to "guide")
    private val AXES = listOf(MotionEvent.AXIS_X to "leftx", MotionEvent.AXIS_Y to "lefty", MotionEvent.AXIS_Z to "rightx", MotionEvent.AXIS_RZ to "righty",
        MotionEvent.AXIS_HAT_X to "hatx", MotionEvent.AXIS_HAT_Y to "haty", MotionEvent.AXIS_LTRIGGER to "lt", MotionEvent.AXIS_BRAKE to "lt2",
        MotionEvent.AXIS_RTRIGGER to "rt", MotionEvent.AXIS_GAS to "rt2")
    private val AXIS_STD = mapOf("hatx-" to "dpleft", "hatx+" to "dpright", "haty-" to "dpup", "haty+" to "dpdown", "lt+" to "triggerleft", "lt2+" to "triggerleft",
        "rt+" to "triggerright", "rt2+" to "triggerright")

    private val down = HashSet<String>()                 // "p:a" pad inputs, "k:W" keys
    private val axisDown = HashMap<Int, Set<String>>()            // device id -> stick and trigger directions
    private val keyDown = HashMap<Int, HashSet<String>>()         // device id -> buttons and keys, as in "down"
    /** Someone waits for a single input (key assignment, controller set-up). */
    var capture by mutableStateOf<((kind: String, input: String, raw: String, device: InputDevice?) -> Unit)?>(null)
    var onHot: ((Hot) -> Unit)? = null
    var used by mutableStateOf(false); private set

    fun isPad(d: InputDevice?) = d != null && !d.isVirtual && (d.sources and InputDevice.SOURCE_GAMEPAD == InputDevice.SOURCE_GAMEPAD || d.sources and InputDevice.SOURCE_JOYSTICK == InputDevice.SOURCE_JOYSTICK)
    fun list(): List<InputDevice> = InputDevice.getDeviceIds().toList().mapNotNull { InputDevice.getDevice(it) }.filter { isPad(it) }
    fun devKey(d: InputDevice) = "%04x:%04x".format(d.vendorId, d.productId)
    fun custom(d: InputDevice): JSONObject? = Cfg.obj("controllers").optJSONObject(devKey(d))
    fun setCustom(d: InputDevice, m: JSONObject?) { val o = Cfg.obj("controllers"); if (m == null) o.remove(devKey(d)) else o.put(devKey(d), m); Cfg.setObj("controllers", o); down.clear(); axisDown.clear(); keyDown.clear() }

    fun name(input: String): String = when (input) {
        "a" -> t("Button bottom (A)", "Taste unten (A)"); "b" -> t("Button right (B)", "Taste rechts (B)"); "x" -> t("Button left (X)", "Taste links (X)"); "y" -> t("Button top (Y)", "Taste oben (Y)")
        "dpup" -> t("D-pad up", "Steuerkreuz hoch"); "dpdown" -> t("D-pad down", "Steuerkreuz runter"); "dpleft" -> t("D-pad left", "Steuerkreuz links"); "dpright" -> t("D-pad right", "Steuerkreuz rechts")
        "leftshoulder" -> "L1 / LB"; "rightshoulder" -> "R1 / RB"; "triggerleft" -> "L2 / LT"; "triggerright" -> "R2 / RT"; "back" -> "Select / −"; "start" -> "Start / +"
        "leftstick" -> "L3"; "rightstick" -> "R3"; "guide" -> "Home"; "leftx-" -> t("Left stick ←", "Linker Stick ←"); "leftx+" -> t("Left stick →", "Linker Stick →")
        "lefty-" -> t("Left stick ↑", "Linker Stick ↑"); "lefty+" -> t("Left stick ↓", "Linker Stick ↓"); "rightx-" -> t("Right stick ←", "Rechter Stick ←"); "rightx+" -> t("Right stick →", "Rechter Stick →")
        "righty-" -> t("Right stick ↑", "Rechter Stick ↑"); "righty+" -> t("Right stick ↓", "Rechter Stick ↓")
        else -> input.replace('_', ' ')
    }

    private fun fromPad(d: InputDevice?, code: Int) = d != null && isPad(d) && (KeyEvent.isGamepadButton(code) || code in KeyEvent.KEYCODE_DPAD_UP..KeyEvent.KEYCODE_DPAD_CENTER || custom(d)?.has("k$code") == true)

    /** true = event used */
    fun key(ev: KeyEvent, inGame: Boolean): Boolean {
        val d = ev.device; val code = ev.keyCode
        if (code == KeyEvent.KEYCODE_BACK || code == KeyEvent.KEYCODE_VOLUME_UP || code == KeyEvent.KEYCODE_VOLUME_DOWN || code == KeyEvent.KEYCODE_VOLUME_MUTE) if (!fromPad(d, code)) return false
        val pad = fromPad(d, code)
        val name = if (pad) custom(d!!)?.optString("k$code")?.ifEmpty { null } ?: KEYS[code] ?: "k$code" else KeyEvent.keyCodeToString(code).removePrefix("KEYCODE_")
        val press = ev.action == KeyEvent.ACTION_DOWN
        capture?.let { c ->
            if (press && ev.repeatCount == 0) c(if (pad) "pad" else "keys", name, if (pad) "k$code" else name, d)
            return true
        }
        if (!inGame) return false
        val held = keyDown.getOrPut(ev.deviceId) { HashSet() }; val id = (if (pad) "p:" else "k:") + name
        if (press) held += id else held -= id
        if (press && ev.repeatCount > 0) return known(if (pad) "pad" else "keys", name)
        return input(if (pad) "pad" else "keys", name, press)
    }

    fun motion(ev: MotionEvent, inGame: Boolean): Boolean {
        val d = ev.device
        if (ev.source and InputDevice.SOURCE_JOYSTICK != InputDevice.SOURCE_JOYSTICK || d == null) return false
        val dead = Cfg.float("controller_deadzone", .4f)
        val cust = custom(d)
        val now = HashSet<String>(); val raw = HashMap<String, String>()
        for ((ax, n) in AXES) {
            val v = ev.getAxisValue(ax)
            if (abs(v) < (if (n[0] == 'l' && n[1] == 't' || n[0] == 'r' && n[1] == 't') .35f else if (n.startsWith("hat")) .5f else dead)) continue
            val r = "x$n" + if (v < 0) "-" else "+"
            val std = cust?.optString(r)?.ifEmpty { null } ?: AXIS_STD[r.drop(1)] ?: r.drop(1)
            now += std; raw[std] = r
        }
        val key = d.id
        val old = axisDown[key] ?: emptySet()
        axisDown[key] = now
        val c = capture
        if (c != null) { (now - old).firstOrNull()?.let { c("pad", it, raw[it]!!, d) }; return true }
        if (!inGame) return false
        for (n in old - now) input("pad", n, false)
        for (n in now - old) input("pad", n, true)
        return true
    }

    /** A device was switched off or lost the connection: it sends no "released" any more. */
    fun removed(id: Int) {
        val gone = keyDown.remove(id).orEmpty() + axisDown.remove(id).orEmpty().map { "p:$it" }
        for (x in gone) if (x in down && keyDown.values.none { x in it } && axisDown.values.none { x.startsWith("p:") && x.drop(2) in it }) input(if (x[0] == 'p') "pad" else "keys", x.drop(2), false)
    }

    private fun known(kind: String, n: String) = ACTIONS.any { n in Cfg.binding(kind, it) }

    private fun input(kind: String, n: String, press: Boolean): Boolean {
        val id = kind[0] + ":" + n
        val was = id in down
        if (press) down += id else down -= id
        if (kind == "pad") used = true
        // Select + Start together = menu
        if (press && kind == "pad" && "p:start" in down && "p:back" in down) { onHot?.invoke(Hot.MENU); release(); return true }
        var hit = false
        for (h in Hot.entries) if (n in Cfg.binding(kind, h.name)) { hit = true; if (press && !was && !h.hold) onHot?.invoke(h) }
        // number keys: save, with Ctrl: load
        val s = Session.active
        if (kind == "keys" && press && !was && n.length == 1 && n[0].isDigit() && !known(kind, n)) {
            val slot = if (n == "0") 10 else n.toInt()
            if ("k:CTRL_LEFT" in down || "k:CTRL_RIGHT" in down) s?.load(slot) else s?.save(slot)
            hit = true
        }
        apply()
        return hit || Btn.entries.any { n in Cfg.binding(kind, it.name) } || kind == "pad"
    }

    private fun on(a: String) = Cfg.binding("pad", a).any { "p:$it" in down } || Cfg.binding("keys", a).any { "k:$it" in down }
    private fun apply() {
        val s = Session.active ?: return
        var j = 0; var h = 0
        for (b in Btn.entries) if (on(b.name)) j = j or (1 shl b.bit)
        for (x in Hot.entries) if (x.hold && on(x.name)) h = h or (1 shl x.ordinal)
        s.pad(j); s.padHold = h
    }
    fun release() { down.clear(); axisDown.clear(); keyDown.clear(); Session.active?.let { it.padJoy = 0; it.padHold = 0 } }
}
