// Pladovia. SPDX-License-Identifier: GPL-3.0-or-later
package app.pladovia.core

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.Path
import android.graphics.RectF
import android.graphics.Typeface
import android.view.HapticFeedbackConstants
import android.view.MotionEvent
import android.view.View
import org.json.JSONObject
import kotlin.math.abs
import kotlin.math.atan2
import kotlin.math.hypot
import kotlin.math.max
import kotlin.math.min

/** On-screen buttons: several fingers, sliding between buttons, free placement in the edit mode. */
@SuppressLint("ViewConstructor", "ClickableViewAccessibility")
class TouchPad(c: Context, private val s: Session, private val onHot: (Hot) -> Unit) : View(c) {
    /** x, y: 0..1 inside the control area; r: half size in dp */
    class El(val id: String, var x: Float, var y: Float, var r: Float) { var px = 0f; var py = 0f; var pr = 0f }

    private val dp = resources.displayMetrics.density
    private val els = ArrayList<El>()
    private val area = RectF()          // where the controls are
    private var land = false
    private var insL = 0; private var insT = 0; private var insR = 0; private var insB = 0
    var editing = false; set(v) { field = v; if (!v) store(); layoutNow() }
    var selected: El? = null; private set
    var onSelect: ((El?) -> Unit)? = null
    private val fill = Paint(Paint.ANTI_ALIAS_FLAG)
    private val line = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.STROKE }
    private val text = Paint(Paint.ANTI_ALIAS_FLAG).apply { textAlign = Paint.Align.CENTER; typeface = Typeface.create("sans-serif-medium", Typeface.NORMAL) }
    private val path = Path()
    private var joy = 0
    private var hold = 0
    private val downHot = HashMap<Int, String>()
    private val fingers = HashMap<Int, String>()      // finger -> element it started on ("" = none, "#" = touch screen)

    private val key get() = (if (s.game.sys.dual) "dual" else if (s.game.sys == Sys.GBA) "gba" else "gb") + if (land) "_land" else "_port"

    fun insets(l: Int, t: Int, r: Int, b: Int) { if (l != insL || t != insT || r != insR || b != insB) { insL = l; insT = t; insR = r; insB = b; layoutNow() } }

    private fun defaults(): List<El> {
        val dual = s.game.sys.dual; val lr = dual || s.game.sys == Sys.GBA
        val o = ArrayList<El>()
        if (!land) {
            if (dual) {
                o += El("DPAD", .19f, .56f, 62f)
                o += El("A", .93f, .56f, 26f); o += El("B", .81f, .78f, 26f); o += El("X", .81f, .34f, 26f); o += El("Y", .69f, .56f, 26f)
                o += El("SELECT", .39f, .88f, 16f); o += El("START", .59f, .88f, 16f)
                o += El("L", .10f, .10f, 21f); o += El("R", .90f, .10f, 21f)
                o += El("MENU", .49f, .12f, 19f); o += El("FF_TOGGLE", .49f, .48f, 19f)
            } else {
                o += El("DPAD", .23f, .47f, 74f)
                o += El("A", .88f, .39f, 36f); o += El("B", .68f, .53f, 36f)
                o += El("SELECT", .37f, .84f, 19f); o += El("START", .60f, .84f, 19f)
                if (lr) { o += El("L", .12f, .09f, 23f); o += El("R", .88f, .09f, 23f) }
                o += El("MENU", .485f, .09f, 20f); o += El("FF_TOGGLE", .90f, .74f, 21f); o += El("REWIND", .10f, .84f, 21f)
            }
        } else {
            o += El("DPAD", .105f, .64f, 66f)
            if (dual) { o += El("A", .955f, .64f, 26f); o += El("B", .90f, .82f, 26f); o += El("X", .90f, .46f, 26f); o += El("Y", .845f, .64f, 26f) }
            else { o += El("A", .94f, .56f, 34f); o += El("B", .86f, .74f, 34f) }
            if (lr) { o += El("L", .07f, .20f, 23f); o += El("R", .93f, .20f, 23f) }
            // one screen fills the height: keep everything beside it. Two screens leave a strip above and below.
            val x = if (dual) .245f else .105f; val y = if (dual) .20f else .06f
            o += El("SELECT", x, .93f, 17f); o += El("START", 1 - x, .93f, 17f)
            o += El("MENU", y, .08f, 18f); o += El("FF_TOGGLE", 1 - y, .08f, 18f)
            if (!dual) o += El("REWIND", .875f, .08f, 18f)
        }
        return o
    }

    private fun loadEls() {
        els.clear()
        val saved = Cfg.obj("touch").optJSONObject(key)
        if (saved == null) els += defaults()
        else for (id in saved.keys()) saved.getJSONArray(id).let { els += El(id, it.getDouble(0).toFloat(), it.getDouble(1).toFloat(), it.getDouble(2).toFloat()) }
    }
    private fun store() {
        val o = JSONObject()
        for (e in els) o.put(e.id, org.json.JSONArray(listOf(e.x, e.y, e.r)))
        val all = Cfg.obj("touch"); all.put(key, o)
        Cfg.setObj("touch", all)
    }
    fun resetLayout() { val all = Cfg.obj("touch"); all.remove(key); Cfg.setObj("touch", all); selected = null; onSelect?.invoke(null); layoutNow() }
    fun has(id: String) = els.any { it.id == id }
    fun toggle(id: String) {
        if (!els.removeAll { it.id == id }) els += El(id, .5f, .5f, 21f)
        selected = els.firstOrNull { it.id == id }
        store(); layoutNow(); onSelect?.invoke(selected)
    }
    fun resize(f: Float) { selected?.let { it.r = (it.r * f).coerceIn(12f, 130f); store(); layoutNow() } }

    override fun onSizeChanged(w: Int, h: Int, ow: Int, oh: Int) = layoutNow()

    /** Splits the view into picture and controls and tells the session where to draw. */
    fun layoutNow() {
        if (width == 0 || height == 0) return
        land = width > height
        val show = Cfg.bool("touch_controls", true) || editing
        val w = width.toFloat(); val h = height.toFloat()
        val full = Cfg.bool("behind_cutout", false)
        val l = if (full) 0f else insL.toFloat(); val r = w - if (full) 0f else insR.toFloat()
        val pic: RectF
        if (land || !show) {
            area.set(insL.toFloat(), insT.toFloat(), w - insR, h - insB)
            pic = RectF(l, if (land) 0f else insT.toFloat(), r, if (land) h else h - insB)
        } else {
            val need = (if (s.game.sys.dual) 268f else 330f) * dp
            val top = insT.toFloat()
            val picH = if (s.game.sys.dual) min(h - top - insB - need, w * 2 / s.game.sys.ratio) else min(h - top - insB - need, max(w * .92f, (h - top) * .45f))
            pic = RectF(l, top, r, top + picH)
            area.set(insL.toFloat(), pic.bottom, w - insR, h - insB)
        }
        loadEls()
        val scale = Cfg.float("touch_size", 1f) * dp * min(1.15f, if (land) area.height() / (330 * dp) else area.width() / (392 * dp)).coerceAtLeast(.7f)
        for (e in els) {
            e.pr = e.r * scale
            val hw = halfW(e)
            val m = min(hw + 6 * dp, area.width() / 2)
            e.px = (area.left + e.x * area.width()).coerceIn(area.left + m, area.right - m)
            e.py = (area.top + e.y * area.height()).coerceIn(area.top + min(e.pr, area.height() / 2), area.bottom - min(e.pr, area.height() / 2))
        }
        s.setView(width, height, pic, land)
        invalidate()
    }
    private fun halfW(e: El) = when (e.id) { "L", "R" -> e.pr * 2.0f; "START", "SELECT" -> e.pr * 1.9f; else -> e.pr }

    // ---------------------------------------------------------------- drawing
    override fun onDraw(c: Canvas) {
        if (!Cfg.bool("touch_controls", true) && !editing) return
        val op = Cfg.float("touch_opacity", if (land) .5f else .9f)
        for (e in els) {
            val on = pressed(e.id)
            val a = ((if (on) 1f else op) * 255).toInt()
            fill.color = if (on) 0xFF8B7CFF.toInt() else 0xFF232838.toInt(); fill.alpha = if (land && !on) a * 7 / 10 else a
            line.color = if (e === selected && editing) 0xFFFFC24B.toInt() else 0xFF5A6382.toInt(); line.alpha = if (editing) 255 else a
            line.strokeWidth = (if (e === selected && editing) 3f else 1.4f) * dp
            text.color = if (on) 0xFF12141D.toInt() else 0xFFE6E9F5.toInt(); text.alpha = a
            val r = e.pr
            when (e.id) {
                "DPAD" -> {
                    fill.alpha = fill.alpha * 6 / 10
                    c.drawCircle(e.px, e.py, r, fill)
                    val w = r * .33f; val l = r * .86f; val k = r * .12f
                    path.reset()
                    path.addRoundRect(e.px - w, e.py - l, e.px + w, e.py + l, k, k, Path.Direction.CW)
                    val p2 = Path().apply { addRoundRect(e.px - l, e.py - w, e.px + l, e.py + w, k, k, Path.Direction.CW) }
                    path.op(p2, Path.Op.UNION)
                    fill.color = 0xFF343B52.toInt(); fill.alpha = a
                    c.drawPath(path, fill); c.drawPath(path, line)
                    for ((b, dx, dy) in listOf(Triple(Btn.UP, 0f, -1f), Triple(Btn.DOWN, 0f, 1f), Triple(Btn.LEFT, -1f, 0f), Triple(Btn.RIGHT, 1f, 0f))) {
                        fill.color = if (joy shr b.bit and 1 == 1) 0xFF8B7CFF.toInt() else 0xFF9AA3C2.toInt(); fill.alpha = a
                        val cx = e.px + dx * r * .6f; val cy = e.py + dy * r * .6f; val t = r * .15f
                        path.reset()
                        path.moveTo(cx + dx * t, cy + dy * t)
                        path.lineTo(cx - dx * t * .7f + dy * t, cy - dy * t * .7f + dx * t)
                        path.lineTo(cx - dx * t * .7f - dy * t, cy - dy * t * .7f - dx * t)
                        path.close()
                        c.drawPath(path, fill)
                    }
                }
                "L", "R", "START", "SELECT" -> {
                    val hw = halfW(e)
                    c.drawRoundRect(e.px - hw, e.py - r, e.px + hw, e.py + r, r, r, fill)
                    c.drawRoundRect(e.px - hw, e.py - r, e.px + hw, e.py + r, r, r, line)
                    label(c, e, e.id, if (e.id.length == 1) r * .95f else r * .72f)
                }
                else -> { c.drawCircle(e.px, e.py, r, fill); c.drawCircle(e.px, e.py, r, line); if (e.id.length == 1) label(c, e, e.id, r * .95f) else symbol(c, e) }
            }
        }
    }
    private fun label(c: Canvas, e: El, s: String, size: Float) { text.textSize = size; c.drawText(s, e.px, e.py - (text.ascent() + text.descent()) / 2, text) }
    private fun symbol(c: Canvas, e: El) {
        val r = e.pr * .42f; val x = e.px; val y = e.py
        val p = Paint(text).apply { style = Paint.Style.FILL; strokeWidth = r * .28f; strokeCap = Paint.Cap.ROUND }
        fun tri(cx: Float, d: Float) { path.reset(); path.moveTo(cx + d * r * .5f, y); path.lineTo(cx - d * r * .45f, y - r * .8f); path.lineTo(cx - d * r * .45f, y + r * .8f); path.close(); c.drawPath(path, p) }
        when (e.id) {
            "MENU" -> for (i in -1..1) c.drawLine(x - r * .8f, y + i * r * .62f, x + r * .8f, y + i * r * .62f, p)
            "FF_TOGGLE", "FF_HOLD" -> { tri(x - r * .4f, 1f); tri(x + r * .55f, 1f); if (e.id == "FF_HOLD") c.drawLine(x - r * .8f, y + r * 1.25f, x + r * .8f, y + r * 1.25f, p) }
            "REWIND" -> { tri(x - r * .55f, -1f); tri(x + r * .4f, -1f) }
            "PAUSE" -> { c.drawLine(x - r * .4f, y - r * .7f, x - r * .4f, y + r * .7f, p); c.drawLine(x + r * .4f, y - r * .7f, x + r * .4f, y + r * .7f, p) }
            else -> label(c, e, when (e.id) { "QSAVE" -> t("SAVE", "SPEI"); "QLOAD" -> t("LOAD", "LADE"); "MIC" -> "MIC"; "TURBO_A" -> "A⁺"; "TURBO_B" -> "B⁺"; "SLOWMO" -> "½×"
                "LAYOUT" -> "▤"; "SWAP" -> "⇅"; "SCREENSHOT" -> "PIC"; "FF_FASTER" -> "+"; "FF_SLOWER" -> "−"; "SLOT_NEXT" -> "S+"; "SLOT_PREV" -> "S−"; "FRAME_ADVANCE" -> "1▸"; else -> "?" }, e.pr * .62f)
        }
    }
    private fun pressed(id: String): Boolean = when {
        id == "DPAD" -> false
        id == "FF_TOGGLE" -> s.fast
        id == "PAUSE" -> s.paused
        id in downHot.values -> true
        else -> Btn.entries.firstOrNull { it.name == id }?.let { joy shr it.bit and 1 == 1 } ?: false
    }

    // ---------------------------------------------------------------- fingers
    private fun hit(x: Float, y: Float): El? {
        var best: El? = null; var bd = 1e9f
        for (e in els) {
            val hw = halfW(e)
            val d = max(abs(x - e.px) / (hw + 9 * dp), abs(y - e.py) / (e.pr + 9 * dp))
            val dd = if (hw == e.pr) hypot(x - e.px, y - e.py) / (e.pr + (if (e.id == "DPAD") 14 else 9) * dp) else d
            if (dd <= 1 && dd < bd) { bd = dd; best = e }
        }
        return best
    }
    private var dragDx = 0f; private var dragDy = 0f

    override fun onTouchEvent(ev: MotionEvent): Boolean {
        if (editing) return edit(ev)
        val i = ev.actionIndex; val id = ev.getPointerId(i)
        when (ev.actionMasked) {
            MotionEvent.ACTION_DOWN, MotionEvent.ACTION_POINTER_DOWN -> {
                if (ev.actionMasked == MotionEvent.ACTION_DOWN) clear(false)
                val e = if (Cfg.bool("touch_controls", true)) hit(ev.getX(i), ev.getY(i)) else null
                fingers[id] = e?.id ?: if (s.game.sys.dual && inScreen(ev.getX(i), ev.getY(i))) "#" else ""
                val h = e?.let { x -> Hot.entries.firstOrNull { it.name == x.id } }
                if (h != null) { downHot[id] = h.name; buzz(); if (h.hold) hold = hold or (1 shl h.ordinal) else onHot(h) }
                if (e == null && !Cfg.bool("touch_controls", true) && !s.game.sys.dual) onHot(Hot.MENU)
            }
            MotionEvent.ACTION_UP, MotionEvent.ACTION_POINTER_UP -> {
                val h = downHot.remove(id)?.let { Hot.valueOf(it) }
                if (h != null && h.hold) hold = hold and (1 shl h.ordinal).inv()
                fingers.remove(id)
            }
            MotionEvent.ACTION_CANCEL -> { clear(true); return true }
        }
        var j = 0; var pen = false
        for (k in 0 until ev.pointerCount) {
            if ((ev.actionMasked == MotionEvent.ACTION_POINTER_UP || ev.actionMasked == MotionEvent.ACTION_UP) && k == i) continue
            val pid = ev.getPointerId(k); val from = fingers[pid] ?: continue
            if (pid in downHot) continue
            val x = ev.getX(k); val y = ev.getY(k)
            if (from == "#") { pen(x, y); pen = true; continue }
            if (from == "DPAD") { j = j or dpad(els.first { it.id == "DPAD" }, x, y); continue }
            val e = hit(x, y) ?: continue
            if (e.id == "DPAD") { if (from == "") j = j or dpad(e, x, y); continue }
            Btn.entries.firstOrNull { it.name == e.id }?.let { j = j or (1 shl it.bit) }
            // thumb between B and A presses both
            if (e.id.length == 1) for (o in els) if (o !== e && o.id.length == 1 && o.id !in "LR" && hypot(x - o.px, y - o.py) < o.pr * 1.12f) j = j or (1 shl Btn.valueOf(o.id).bit)
        }
        if (j and joy.inv() != 0) buzz()
        s.pen(pen)
        val changed = j != joy || s.touchHold != hold
        joy = j; s.press(j); s.touchHold = hold
        if (changed || ev.actionMasked != MotionEvent.ACTION_MOVE) invalidate()
        return true
    }
    private fun clear(all: Boolean) { fingers.clear(); downHot.clear(); hold = 0; joy = 0; if (all) { s.touchJoy = 0; s.touchHold = 0; s.ptrDown = false; invalidate() } }
    fun release() = clear(true)

    private fun dpad(e: El, x: Float, y: Float): Int {
        val dx = x - e.px; val dy = y - e.py
        if (hypot(dx, dy) < e.pr * .2f) return 0
        val a = Math.toDegrees(atan2(dy, dx).toDouble())        // 0 = right, 90 = down
        val diag = Cfg.bool("touch_diagonals", true)
        val w = if (diag) 63.0 else 45.0
        fun near(c: Double) = abs((a - c + 540) % 360 - 180) <= w
        var j = 0
        if (near(0.0)) j = j or (1 shl Btn.RIGHT.bit)
        if (near(90.0)) j = j or (1 shl Btn.DOWN.bit)
        if (near(180.0)) j = j or (1 shl Btn.LEFT.bit)
        if (near(-90.0)) j = j or (1 shl Btn.UP.bit)
        return j
    }
    private fun inScreen(x: Float, y: Float) = s.touchRect?.let { RectF(it).apply { inset(-12 * dp, -12 * dp) }.contains(x, y) } ?: false
    private fun pen(x: Float, y: Float) {
        val r = s.touchRect ?: return
        val lw = s.game.sys.lower
        s.ptrX = (1 - lw) / 2 + ((x - r.left) / r.width()).coerceIn(0f, .999f) * lw
        s.ptrY = .5f + ((y - r.top) / r.height()).coerceIn(0f, .998f) / 2
    }
    private fun buzz() { if (Cfg.bool("haptics", true)) performHapticFeedback(HapticFeedbackConstants.KEYBOARD_TAP) }

    private fun edit(ev: MotionEvent): Boolean {
        when (ev.actionMasked) {
            MotionEvent.ACTION_DOWN -> { selected = hit(ev.x, ev.y); selected?.let { dragDx = it.px - ev.x; dragDy = it.py - ev.y }; onSelect?.invoke(selected); invalidate() }
            MotionEvent.ACTION_MOVE -> selected?.let {
                it.x = ((ev.x + dragDx - area.left) / area.width()).coerceIn(0f, 1f); it.y = ((ev.y + dragDy - area.top) / area.height()).coerceIn(0f, 1f)
                it.px = area.left + it.x * area.width(); it.py = area.top + it.y * area.height()
                invalidate()
            }
            MotionEvent.ACTION_UP -> { val id = selected?.id; store(); layoutNow(); selected = els.firstOrNull { it.id == id }; onSelect?.invoke(selected); invalidate() }
        }
        return true
    }
}
