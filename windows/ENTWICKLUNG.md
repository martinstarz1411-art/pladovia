# Pladovia – notes for developers

Python 3.12, pygame-ce (SDL 2), numpy, libretro cores through `ctypes`. No other run-time dependency.

## Run from source

    python -m venv _venv
    _venv\Scripts\python -m pip install -r build\requirements.txt
    _venv\Scripts\python pladovia.py [game file]

| Environment variable | Meaning |
|---|---|
| `EMU_DATA_DIR` | folder for all user data (tests must set it) |
| `EMU_ADDON_DIR` | folder that contains an `emu` directory with add-on modules |
| `EMU_DEBUG_TIMING` | log slow frames |

## Layout

| Path | Content |
|---|---|
| `pladovia.py` | start script |
| `emu/brand.py` | name, version, publisher, identifiers, colours – the only place to change them |
| `emu/i18n.py`, `emu/lang/` | `t("English text", name=…)`; one table per further language |
| `emu/config.py` | folders (`DATA`, `DIRS`, `RES`), settings with safe merging between several windows, default keys |
| `emu/paths.py` | games folder, native folder and file dialogs |
| `emu/roms.py` | systems, library scan, core selection, default core options |
| `emu/libretro.py` | libretro front end: loads a core, video/audio/input callbacks, memory, states |
| `emu/session.py` | a running game: battery save with backups, save states, rewind, cheats |
| `emu/audio.py`, `emu/timing.py` | sound output with rate control, fast-forward pacing |
| `emu/gamepads.py` | controllers (SDL mappings, guided setup for unknown models) |
| `emu/gfx.py`, `emu/ui.py` | drawing (textures, text, icons) and menus |
| `emu/library.py`, `emu/menus.py`, `emu/app.py` | library page, all menu pages, window and main loop |
| `emu/importer.py` | copies data of an earlier version, never overwrites newer files |
| `emu/extensions.py` | hooks for an optional add-on |
| `cores/`, `controllers/`, `licenses/`, `assets/` | resources that are shipped |
| `build/` | icons, PyInstaller, installer, archives, release check |
| `tests/` | tests, see below |

`config`, `paths`, `roms`, `libretro`, `session`, `i18n` and `brand` do not import pygame. A different user interface
(for example on a phone) can use them without a window:

    from emu import config, roms
    from emu.session import Session
    s = Session(roms.Game(path), config.Config(), log=print)
    s.start()
    s.core.run(); s.after_frame()          # picture: s.core.frame
    s.close(playtime)

## File formats

* `saves/<name>.srm`, `.rtc`: raw battery save and clock, as used by other libretro front ends.
* `saves/backups/`: up to 10 dated copies per game, made before the first change in a session.
* `states/<name>.<auto|slotN>.state`: `RLUME1`, length of the JSON header (4 bytes, little endian), JSON header, zlib data
  of the core. Files with the older 6-byte magic of the previous version have the same layout and are read as well.
* `cheats/<name>.json`, `config.json`: UTF-8 JSON.

`<name>` is the file name of the game without extension.

## Add-ons

`emu/extensions.py` looks for a module `emu.addon`. It is found if the add-on directory was appended to `emu.__path__`
(`EMU_ADDON_DIR`, or `addon/` next to the resources) or if its files were merged into the package.
`patch(name, namespace)` can change `config`, `paths`, `roms` and `hints`; `extend(name, cls)` can replace the classes
`Game`, `Session` and `App`. The `ext_*` methods of these classes are the hook points. `brand_local.py` overrides values
of `brand.py`.

## Tests

    _venv\Scripts\python tests\run.py --roms <folder with your own games>

No games are part of the repository. The tests look for one file of every system in the folder. `tests\test_cores.py --all`
checks every file. To test a frozen build, run `build\build.py --only-program` and then
`tests\run.py --roms <folder> --program _build\dist\Pladovia\devtest.exe`; `devtest.exe` executes a test script inside
the frozen program and is never part of a release. `TEST_OUT=<folder>` stores pictures of the pages.

The Microsoft C++ runtime (`vcruntime140*.dll`, `msvcp140.dll`) is not distributed with the program, because the GPL does not
allow it to be shipped together with it. `build.py` removes the files and changes the import of two numpy modules from numpy's
renamed copy to the system file. The installer checks the installed version and links to the official download.
In the portable edition `Pladovia.exe` is a small start program (`build\launcher.cs`, compiled with the C# compiler of
Windows) that does the same check and then starts `PladoviaApp.exe`, the application itself.

## Release

    _venv\Scripts\python build\build.py              # program folder, portable ZIP, installer, source ZIP
    _venv\Scripts\python build\check_neutral.py      # examines the finished files

The steps are described at the top of `build/build.py`.
