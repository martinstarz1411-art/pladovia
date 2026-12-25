// Pladovia. SPDX-License-Identifier: GPL-3.0-or-later
package app.pladovia.core

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.net.Uri
import android.os.ParcelFileDescriptor
import android.provider.DocumentsContract
import android.provider.OpenableColumns
import java.io.File
import java.io.FileInputStream
import java.nio.ByteBuffer
import java.nio.ByteOrder

/** lower: width of the lower screen compared with the upper one, ratio: width : height of the upper screen */
class Sys(val id: String, val cores: List<String>, val dual: Boolean, val types: List<String> = listOf(id.lowercase()), val lower: Float = 1f, val ratio: Float = 4f / 3f,
          val colors: List<Long>) : Comparable<Sys> {
    override fun compareTo(other: Sys) = entries.indexOf(this) - entries.indexOf(other)
    companion object {
        val GB = Sys("GB", listOf("mgba"), false, colors = listOf(0xFF4C6B3C, 0xFF1F2E1B))
        val GBC = Sys("GBC", listOf("mgba"), false, colors = listOf(0xFF8A3FA0, 0xFF2B1840))
        val GBA = Sys("GBA", listOf("mgba"), false, colors = listOf(0xFF4350B8, 0xFF191D45))
        val NDS = Sys("NDS", listOf("melondsds", "desmume"), true, colors = listOf(0xFF2B7D8C, 0xFF10303A))
        /** add-ons may append systems */
        var entries = listOf(GB, GBC, GBA, NDS)
        val types get() = entries.flatMap { it.types }.joinToString { ".$it" }
        fun of(name: String): Sys? { val e = name.substringAfterLast('.', "").lowercase(); return entries.firstOrNull { e in it.types } }
    }
}

/** key: equal for all versions of a game, group: name of the game, name: what distinguishes this version (may be empty) */
class Version(val key: String, val group: String, val name: String)

/** A game file: either inside the app folder or in a folder the user has opened for the app. */
class Game(val name: String, val uri: Uri, val file: File?, val size: Long, otherStem: String? = null) {
    /** name of all save files */
    val stem = otherStem ?: name.substringBeforeLast('.')
    val sys = Sys.of(name)!!
    /** cleaned file name: without bracketed notes, underscores as blanks */
    val title: String = Hooks.title(this) ?: stem.replace('_', ' ').replace(Regex("""\s*[(\[][^)\]]*[)\]]"""), "").trim().ifEmpty { stem }
    val version: Version = Hooks.version(this) ?: Version("${sys.id}|${title.lowercase()}", title, Regex("""[(\[]([^)\]]*)[)\]]""").findAll(stem).joinToString { it.groupValues[1].trim() })

    fun open(c: Context): ParcelFileDescriptor? =
        if (file != null) ParcelFileDescriptor.open(file, ParcelFileDescriptor.MODE_READ_ONLY) else c.contentResolver.openFileDescriptor(uri, "r")
}

object Library {
    fun scan(c: Context): List<Game> {
        val out = LinkedHashMap<String, Game>()
        for (d in listOf(Dirs.games) + Hooks.extraFolders()) d.listFiles()?.forEach {
            if (it.isFile && Sys.of(it.name) != null && Hooks.accept(it)) out[it.name] = Game(it.name, Uri.fromFile(it), it, it.length())
        }
        for (s in Cfg.list("folders")) runCatching { tree(c, Uri.parse(s), null, 0, out) }
        return out.values.sortedBy { Hooks.addOn?.order(it) ?: it.title.lowercase() }
    }

    private fun tree(c: Context, tree: Uri, doc: String?, depth: Int, out: MutableMap<String, Game>) {
        val id = doc ?: DocumentsContract.getTreeDocumentId(tree)
        val kids = DocumentsContract.buildChildDocumentsUriUsingTree(tree, id)
        val cols = arrayOf(DocumentsContract.Document.COLUMN_DOCUMENT_ID, DocumentsContract.Document.COLUMN_DISPLAY_NAME,
            DocumentsContract.Document.COLUMN_MIME_TYPE, DocumentsContract.Document.COLUMN_SIZE)
        c.contentResolver.query(kids, cols, null, null, null)?.use { q ->
            while (q.moveToNext()) {
                val child = q.getString(0); val n = q.getString(1) ?: continue
                if (q.getString(2) == DocumentsContract.Document.MIME_TYPE_DIR) { if (depth < 3) tree(c, tree, child, depth + 1, out) }
                else if (Sys.of(n) != null && n !in out) out[n] = Game(n, DocumentsContract.buildDocumentUriUsingTree(tree, child), null, q.getLong(3))
            }
        }
    }

    /** Copies picked files into the app folder. Returns the number of games taken over. */
    fun import(c: Context, uris: List<Uri>): Int {
        var n = 0
        for (u in uris) {
            val name = displayName(c, u) ?: continue
            if (Sys.of(name) == null) continue
            val dst = File(Dirs.games, File(name).name)
            if (dst.exists()) { n++; continue }
            val tmp = File(dst.path + ".part")
            val ok = runCatching { c.contentResolver.openInputStream(u)!!.use { i -> tmp.outputStream().use { i.copyTo(it, 1 shl 20) } }; tmp.renameTo(dst) }.getOrDefault(false)
            if (ok) n++ else tmp.delete()
        }
        return n
    }

    fun displayName(c: Context, u: Uri): String? =
        c.contentResolver.query(u, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { if (it.moveToFirst()) it.getString(0) else null }

    fun coverFile(g: Game) = File(Dirs.covers, g.stem + ".png")
    private val icons = HashMap<String, Bitmap?>()

    /** Own cover, edition artwork, or the picture inside the game file. */
    fun cover(c: Context, g: Game): Bitmap? = synchronized(icons) {
        icons.getOrPut(g.name) {
            val f = coverFile(g)
            if (f.exists()) BitmapFactory.decodeFile(f.path)
            else Hooks.cover(c, g) ?: if (g.sys == Sys.NDS) runCatching { dsIcon(c, g) }.getOrNull() else null
        }
    }
    fun forgetCover(g: Game) = synchronized(icons) { icons.remove(g.name) }

    private fun dsIcon(c: Context, g: Game): Bitmap? = g.open(c)?.use { fd ->
        FileInputStream(fd.fileDescriptor).channel.use { ch ->
            fun read(off: Long, n: Int): ByteBuffer { val b = ByteBuffer.allocate(n).order(ByteOrder.LITTLE_ENDIAN); while (b.hasRemaining()) if (ch.read(b, off + b.position()) <= 0) break; b.flip(); return b }
            val off = read(0x68, 4).int.toLong() and 0xFFFFFFFFL
            if (off == 0L) return null
            val b = read(off + 0x20, 0x220)
            val pal = IntArray(16) { i -> val v = b.getShort(0x200 + i * 2).toInt(); fun x(s: Int): Int { val q = v shr s and 31; return q shl 3 or (q shr 2) }
                if (i == 0) 0 else 0xFF000000.toInt() or (x(0) shl 16) or (x(5) shl 8) or x(10) }
            val px = IntArray(1024)
            for (i in 0 until 512) { val tile = i / 32; val y = tile / 4 * 8 + i % 32 / 4; val x = tile % 4 * 8 + i % 4 * 2; val v = b.get(i).toInt()
                px[y * 32 + x] = pal[v and 15]; px[y * 32 + x + 1] = pal[v shr 4 and 15] }
            Bitmap.createBitmap(px, 32, 32, Bitmap.Config.ARGB_8888)
        }
    }
}
