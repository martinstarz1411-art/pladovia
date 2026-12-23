# PyInstaller: one folder, all libraries as separate files (LGPL parts stay replaceable).
# Values come from build.py through environment variables.
import json
import os

from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo,
                                                 VarStruct, VSVersionInfo)

cfg = json.loads(os.environ["APP_BUILD"])
src = cfg["src"]
ver = tuple(int(x) for x in cfg["version"].split(".")) + (0,)
version = VSVersionInfo(
    ffi=FixedFileInfo(filevers=ver, prodvers=ver, mask=0x3F, flags=0, OS=0x40004, fileType=1, subtype=0, date=(0, 0)),
    kids=[StringFileInfo([StringTable("040904B0", [
        StringStruct("CompanyName", cfg["publisher"]), StringStruct("FileDescription", cfg["name"]),
        StringStruct("FileVersion", cfg["version"]), StringStruct("InternalName", cfg["exe"]),
        StringStruct("LegalCopyright", cfg["copyright"] + ", " + cfg["license"]),
        StringStruct("OriginalFilename", cfg["exe"] + ".exe"), StringStruct("ProductName", cfg["name"]),
        StringStruct("ProductVersion", cfg["version"])])]), VarFileInfo([VarStruct("Translation", [1033, 1200])])])

datas = [(os.path.join(src, "assets", f), "assets") for f in ("icon-256.png", "icon.ico")]
for d in ("cores", "controllers", "licenses"):
    datas.append((os.path.join(src, d), d))
datas += [(os.path.join(src, "LICENSE.txt"), "."), *cfg["datas"]]

a = Analysis([os.path.join(src, "pladovia.py"), os.path.join(src, "build", "devtest.py")], pathex=[src],
             datas=datas, hiddenimports=["emu.lang.de"] + cfg["hidden"], excludes=cfg["excludes"], noarchive=False,
             optimize=0)


def wanted(entry):
    name = entry[0].replace("\\", "/").lower()
    base = name.rsplit("/", 1)[-1]
    if base.startswith("api-ms-win-") or base == "ucrtbase.dll":      # part of Windows 10 and later
        return False
    return not (base in cfg["drop"] or name.startswith(("pygame/docs", "pygame/examples", "pygame/tests")))


a.binaries = [x for x in a.binaries if wanted(x)]
a.datas = [x for x in a.datas if wanted(x)]
pyz = PYZ(a.pure)
common = dict(exclude_binaries=True, upx=False, icon=os.path.join(src, "assets", "icon.ico"))
main = EXE(pyz, [s for s in a.scripts if s[0] != "devtest"], [], name=cfg["exe"], console=False, version=version, **common)
dev = EXE(pyz, [s for s in a.scripts if s[0] != "pladovia"], [], name="devtest", console=True, **common)
coll = COLLECT(main, dev, a.binaries, a.datas, upx=False, name=cfg["exe"])
