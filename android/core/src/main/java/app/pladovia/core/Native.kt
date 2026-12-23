// Pladovia. SPDX-License-Identifier: GPL-3.0-or-later
package app.pladovia.core

import android.view.Surface

/** Interface to the native host. Everything except sound volume must be called on the emulation thread. */
object Native {
    init { System.loadLibrary("pladovia") }

    @JvmStatic external fun open(lib: String, sys: String, save: String, options: Array<String>, language: Int): String?
    @JvmStatic external fun load(fd: Int, name: String): String?
    @JvmStatic external fun close()
    @JvmStatic external fun reset()
    @JvmStatic external fun run(joy: Int, px: Int, py: Int, down: Boolean, video: Boolean, audio: Boolean)
    @JvmStatic external fun stats(out: DoubleArray)
    @JvmStatic external fun coreName(): String
    @JvmStatic external fun window(surface: Surface?)
    @JvmStatic external fun draw(quads: FloatArray, n: Int, mode: Int, rgb: Int): Boolean
    @JvmStatic external fun destroyGfx()
    @JvmStatic external fun serialize(): ByteArray?
    @JvmStatic external fun unserialize(data: ByteArray): Boolean
    @JvmStatic external fun memory(id: Int): ByteArray?
    @JvmStatic external fun setMemory(id: Int, data: ByteArray): Boolean
    @JvmStatic external fun memoryHash(id: Int): Long
    @JvmStatic external fun rewindPush(): Boolean
    @JvmStatic external fun rewindPop(): Boolean
    @JvmStatic external fun rewindClear()
    @JvmStatic external fun fastCores(): Int
    @JvmStatic external fun pictureQueue(n: Int)
    @JvmStatic external fun cheats(codes: Array<String>)
    @JvmStatic external fun options(): Array<String>
    @JvmStatic external fun setOption(key: String, value: String)
    @JvmStatic external fun message(): String?
    @JvmStatic external fun frame(out: IntArray): Int
    @JvmStatic external fun soundStart(latencyMs: Int): Boolean
    @JvmStatic external fun soundStop()
    @JvmStatic external fun soundBroken(): Boolean
    @JvmStatic external fun soundClear()
    @JvmStatic external fun soundVolume(v: Float)
}
