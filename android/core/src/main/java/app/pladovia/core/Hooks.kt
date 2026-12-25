// Pladovia. SPDX-License-Identifier: GPL-3.0-or-later
package app.pladovia.core

import android.content.Context
import android.graphics.Bitmap
import androidx.compose.runtime.Composable
import java.io.File

/** Extension point: an edition of the app may add its own features here. The standard edition uses none. */
interface AddOn {
    fun init(c: Context) {}
    fun title(g: Game): String? = null
    /** versions of the same game share a tile, null = as in the standard edition */
    fun version(g: Game): Version? = null
    /** sort key in the library */
    fun order(g: Game): String? = null
    fun cover(c: Context, g: Game): Bitmap? = null
    fun extraFolders(): List<File> = emptyList()
    fun accept(f: File): Boolean = true
    /** Game file that is really started (same saves). Runs in the background, may take a while. */
    fun prepare(c: Context, g: Game, progress: (String) -> Unit): File? = null
    fun coreOptions(g: Game, o: MutableMap<String, String>) {}
    // emulation thread
    fun started(s: Session) {}
    fun frame(s: Session) {}
    fun joypad(s: Session, joy: Int): Int = joy
    /** the game waits because of [Session.blocked] */
    fun idle(s: Session) {}
    fun stopping(s: Session) {}
    fun allowStates(s: Session): Boolean = true
    fun allowRewind(s: Session): Boolean = true
    /** Demanding system: may switch the display to a higher refresh rate when the game is too slow, see [Session.highRate] */
    fun demanding(s: Session): Boolean = false
    // screen
    /** always present, above everything */
    @Composable fun Layer() {}
    @Composable fun LibraryTop(nav: (String) -> Unit) {}
    @Composable fun GameActions(g: Game, nav: (String) -> Unit, refresh: () -> Unit) {}
    @Composable fun MenuActions(s: Session, close: () -> Unit) {}
    @Composable fun Overlay(s: Session) {}
    @Composable fun Screen(route: String, back: () -> Unit) {}
}

object Hooks {
    var addOn: AddOn? = null
    /** starts a game / leaves the running one (main thread), set by the activity */
    var launch: ((Game, Boolean) -> Unit)? = null
    var leave: (() -> Unit)? = null
    fun title(g: Game) = addOn?.title(g)
    fun version(g: Game) = addOn?.version(g)
    fun cover(c: Context, g: Game) = addOn?.cover(c, g)
    fun extraFolders() = addOn?.extraFolders() ?: emptyList()
    fun accept(f: File) = addOn?.accept(f) ?: true
}
